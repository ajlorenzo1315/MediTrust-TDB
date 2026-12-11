// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
import "./MediTrust.sol";

/// @notice Administrative referral between organizations. Clinical reasons remain encrypted off-chain.
contract ReferralRegistry {
    IdentityGovernance public immutable identity;
    MedicalRecords public immutable medical;
    Appointments public immutable appointments;
    enum State { None, Requested, Accepted, Waiting, Scheduled, Attended, Rejected, Cancelled }
    struct Referral {
        bytes32 record;
        address patient;
        address sender;
        address recipient;
        uint64 created;
        uint64 updated;
        State state;
        bytes32 appointment;
    }
    mapping(bytes32 => Referral) public referrals;
    mapping(address => bytes32[]) private related;
    mapping(bytes32 => bytes32) public appointmentReferral;
    mapping(bytes32 => bytes32) public activeReferral;
    event ReferralRequested(bytes32 indexed id, address indexed sender, address indexed recipient, bytes32 record);
    event ReferralState(bytes32 indexed id, address indexed actor, State state, bytes32 appointment);
    constructor(address i, address m, address a) { identity = IdentityGovernance(i); medical = MedicalRecords(m); appointments = Appointments(a); }
    function _key(bytes32 record, address sender, address recipient) private pure returns (bytes32) { return keccak256(abi.encode(record, sender, recipient)); }
    function _authorized(Referral storage r) private view returns (bool) {
        return !medical.superseded(r.record) && identity.isRole(r.sender, IdentityGovernance.Role.Doctor) && identity.isRole(r.recipient, IdentityGovernance.Role.Doctor) && identity.hasAccess(r.patient, r.sender, 1) && identity.hasAccess(r.patient, r.recipient, 1);
    }
    function request(bytes32 id, bytes32 record, address recipient) external {
        (address patient, address author, bytes32 digest,,) = medical.records(record);
        (,uint32 fromOrg,) = identity.members(msg.sender);
        (,uint32 toOrg,) = identity.members(recipient);
        require(id != bytes32(0) && referrals[id].state == State.None && author != address(0) && digest != bytes32(0) && fromOrg != toOrg, "invalid referral");
        require(activeReferral[_key(record,msg.sender,recipient)] == bytes32(0), "duplicate pending referral");
        referrals[id] = Referral(record,patient,msg.sender,recipient,uint64(block.timestamp),uint64(block.timestamp),State.Requested,bytes32(0));
        require(_authorized(referrals[id]), "access denied");
        activeReferral[_key(record,msg.sender,recipient)] = id;
        related[patient].push(id); related[msg.sender].push(id); related[recipient].push(id);
        emit ReferralRequested(id,msg.sender,recipient,record);
    }
    function _move(bytes32 id, State next) private {
        Referral storage r = referrals[id]; r.state = next; r.updated = uint64(block.timestamp);
        if (next == State.Attended || next == State.Rejected || next == State.Cancelled) delete activeReferral[_key(r.record,r.sender,r.recipient)];
        emit ReferralState(id,msg.sender,next,r.appointment);
    }
    function respond(bytes32 id, bool accept) external {
        Referral storage r = referrals[id]; require(r.state == State.Requested && msg.sender == r.recipient, "not recipient or not pending");
        if (accept) require(_authorized(r), "access denied");
        _move(id,accept ? State.Accepted : State.Rejected);
    }
    function waitlist(bytes32 id) external {
        Referral storage r = referrals[id]; require(r.state == State.Accepted && msg.sender == r.recipient && _authorized(r), "not accepted or not authorized");
        _move(id,State.Waiting);
    }
    // Capacity and collision checks remain in Appointments; a confirmed appointment can be linked once.
    function linkAppointment(bytes32 id, bytes32 appointment) external {
        Referral storage r = referrals[id];
        require((r.state == State.Accepted || r.state == State.Waiting) && (msg.sender == r.patient || msg.sender == r.recipient) && _authorized(r), "not schedulable");
        (address patient,address doctor,uint64 day,uint8 slot,uint8 state) = appointments.appointments(appointment);
        require(appointment != bytes32(0) && state == 1 && patient == r.patient && doctor == r.recipient && day + uint64(slot)*3600 > block.timestamp && appointmentReferral[appointment] == bytes32(0), "invalid appointment");
        r.appointment = appointment; appointmentReferral[appointment] = id; _move(id,State.Scheduled);
    }
    function reopen(bytes32 id) external {
        Referral storage r = referrals[id]; require(r.state == State.Scheduled && (msg.sender == r.patient || msg.sender == r.recipient), "not scheduled");
        (,,,,uint8 state) = appointments.appointments(r.appointment);
        require(state == 2, "appointment not cancelled");
        r.appointment = bytes32(0); _move(id,State.Waiting);
    }
    function complete(bytes32 id) external {
        Referral storage r = referrals[id]; require(r.state == State.Scheduled && msg.sender == r.recipient && identity.isRole(msg.sender,IdentityGovernance.Role.Doctor), "not recipient or not scheduled");
        (,,,,uint8 state) = appointments.appointments(r.appointment); require(state == 3, "appointment not completed"); _move(id,State.Attended);
    }
    function cancel(bytes32 id) external {
        Referral storage r = referrals[id]; require(uint8(r.state) >= uint8(State.Requested) && uint8(r.state) <= uint8(State.Scheduled) && (msg.sender == r.patient || msg.sender == r.sender || msg.sender == r.recipient), "not cancellable");
        // A scheduled appointment is a separate resource; cancel it first.
        if (r.state == State.Scheduled) { (,,,,uint8 state) = appointments.appointments(r.appointment); require(state == 2, "cancel appointment first"); }
        _move(id,State.Cancelled);
    }
    function getReferrals(address account) external view returns (bytes32[] memory) { return related[account]; }
}

/// @notice Append-only salted commitments. Inclusion is not proof of clinical truth or completeness.
contract AuditRegistry {
    IdentityGovernance public immutable identity;
    struct Batch { bytes32 root; bytes32 encryptedDigest; uint32 count; uint64 created; }
    mapping(address => uint64) public sequence;
    mapping(address => mapping(uint64 => Batch)) public batches;
    event AuditAnchored(address indexed writer, uint64 indexed sequence, bytes32 root, bytes32 encryptedDigest, uint32 count);
    constructor(address registry) { identity = IdentityGovernance(registry); }
    function anchor(bytes32 root, bytes32 encryptedDigest, uint32 count, uint64 expectedSequence) external {
        require(identity.isRole(msg.sender,IdentityGovernance.Role.Doctor) || identity.isRole(msg.sender,IdentityGovernance.Role.Patient) || identity.isRole(msg.sender,IdentityGovernance.Role.Lab), "not clinical participant");
        require(root != bytes32(0) && encryptedDigest != bytes32(0) && count > 0 && count <= 256 && expectedSequence == sequence[msg.sender]+1, "invalid batch");
        sequence[msg.sender] = expectedSequence;
        batches[msg.sender][expectedSequence] = Batch(root,encryptedDigest,count,uint64(block.timestamp));
        emit AuditAnchored(msg.sender,expectedSequence,root,encryptedDigest,count);
    }
    function verify(address writer, uint64 seq, bytes32 commitment, bytes32[] calldata proof) external view returns (bool) {
        if (proof.length > 8 || batches[writer][seq].root == bytes32(0)) return false;
        bytes32 h = keccak256(abi.encodePacked(bytes1(0x00),commitment));
        for (uint256 i; i < proof.length; ++i) {
            bytes32 s = proof[i]; h = h < s ? keccak256(abi.encodePacked(bytes1(0x01),h,s)) : keccak256(abi.encodePacked(bytes1(0x01),s,h));
        }
        return h == batches[writer][seq].root;
    }
}
