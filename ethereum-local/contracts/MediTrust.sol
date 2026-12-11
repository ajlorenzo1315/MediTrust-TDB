// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Academic prototype. Addresses and transaction metadata are visible on the ledger.
contract IdentityGovernance {
    enum Role { None, Admin, Patient, Doctor, Lab, Pharmacy, Manufacturer, Authority }
    struct Member { Role role; uint32 org; bool active; }
    mapping(address => Member) public members;
    mapping(uint32 => bool) public organizations;
    mapping(uint32 => address) public delegates;
    mapping(address => bool) public governor;
    address public immutable admin;
    uint256 public proposalCount;
    struct Proposal { uint32 org; address delegate; uint8 approvals; bool executed; }
    mapping(uint256 => Proposal) public proposals;
    mapping(uint256 => mapping(address => bool)) public voted;
    // 64 + 64 + 64 + 32 = 224 bits in a single storage slot per pair.
    struct Grant { uint64 clinicalExpiry; uint64 pharmacyExpiry; uint64 epoch; uint32 scopes; }
    mapping(address => mapping(address => Grant)) private grants;
    mapping(address => uint64) public consentEpoch;
    mapping(address => uint256) public consentNonce;
    event ConsentReset(address indexed patient, uint64 epoch);
    bytes32 private constant DOMAIN_TYPEHASH = keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)");
    bytes32 private constant GRANT_TYPEHASH = keccak256("Grant(address patient,address professional,uint8 scope,uint64 expiry,uint64 epoch,uint256 nonce,uint64 deadline)");
    function domainSeparator() public view returns (bytes32) {
        return keccak256(abi.encode(DOMAIN_TYPEHASH, keccak256("MediTrustConsent"), keccak256("4"), block.chainid, address(this)));
    }
    function permissions(address patient, address professional, uint8 scope) public view returns (uint64) {
        Grant storage g = grants[patient][professional];
        if (g.epoch != consentEpoch[patient] || (scope != 1 && scope != 2) || (g.scopes & uint32(scope)) == 0) return 0;
        return scope == 1 ? g.clinicalExpiry : g.pharmacyExpiry;
    }
    event MemberRegistered(address indexed account, Role role, uint32 org);
    event AccessChanged(address indexed patient, address indexed professional, uint8 scope, uint64 expiry);
    event OrganizationProposed(uint256 indexed id, uint32 org, address delegate);
    event OrganizationVote(uint256 indexed id, address voter);
    event OrganizationActivated(uint32 indexed org, address delegate);
    constructor(address[3] memory governors) {
        admin = msg.sender;
        members[msg.sender] = Member(Role.Admin, 0, true);
        for (uint32 i = 0; i < 3; i++) {
            require(governors[i] != address(0) && !governor[governors[i]], "duplicate governor");
            organizations[i+1] = true; delegates[i+1] = governors[i]; governor[governors[i]] = true;
            emit OrganizationActivated(i+1, governors[i]);
        }
        // Pre-accredited synthetic lab, pharmacy, manufacturer and authority.
        for (uint32 i = 4; i <= 7; i++) organizations[i] = true;
        organizations[9] = true; // Independent second pharmacy in the lab.
    }
    function isRole(address who, Role role) public view returns (bool) {
        Member memory m = members[who];
        return m.active && m.role == role && (m.org == 0 || organizations[m.org]);
    }
    function register(address who, Role role, uint32 org) external {
        require(msg.sender == admin || (organizations[org] && delegates[org] == msg.sender && role == Role.Doctor), "not registrar");
        require(who != address(0) && members[who].role == Role.None && role != Role.None && role != Role.Admin, "invalid member");
        require((role == Role.Patient && org == 0) || (role != Role.Patient && org != 0 && organizations[org]), "invalid organization");
        members[who] = Member(role, org, true); emit MemberRegistered(who, role, org);
    }
    function proposeOrganization(uint32 org, address delegate) external returns (uint256 id) {
        require(governor[msg.sender] && org != 0 && !organizations[org] && delegate != address(0) && !governor[delegate], "invalid proposal");
        id = ++proposalCount; proposals[id] = Proposal(org, delegate, 0, false);
        emit OrganizationProposed(id, org, delegate);
    }
    function voteOrganization(uint256 id) external {
        Proposal storage p = proposals[id];
        require(governor[msg.sender] && p.org != 0 && !p.executed && !voted[id][msg.sender], "invalid vote");
        voted[id][msg.sender] = true; p.approvals++; emit OrganizationVote(id, msg.sender);
        if (p.approvals >= 2) {
            require(!organizations[p.org] && !governor[p.delegate], "already registered");
            p.executed = true; organizations[p.org] = true; delegates[p.org] = p.delegate;
            // Fixed original 3 governors; new delegate can register doctors but does not expand quorum.
            emit OrganizationActivated(p.org, p.delegate);
        }
    }
    function _grant(address patient, address professional, uint8 scope, uint64 expiry) private {
        require(isRole(patient, Role.Patient), "only patient");
        require(scope == 1 || scope == 2, "invalid scope");
        require(expiry > block.timestamp && expiry <= block.timestamp + 365 days, "invalid expiry");
        if (scope == 1) require(isRole(professional, Role.Doctor) || isRole(professional, Role.Lab), "clinical role");
        else require(isRole(professional, Role.Pharmacy), "pharmacy role");
        Grant storage g = grants[patient][professional];
        if (g.epoch != consentEpoch[patient]) { delete grants[patient][professional]; g.epoch = consentEpoch[patient]; }
        if (scope == 1) g.clinicalExpiry = expiry; else g.pharmacyExpiry = expiry;
        g.scopes |= uint32(scope);
        ++consentNonce[patient];
        emit AccessChanged(patient, professional, scope, expiry);
    }
    function grant(address professional, uint8 scope, uint64 expiry) external { _grant(msg.sender, professional, scope, expiry); }
    // Any relayer may submit, but only the patient's signature authorizes this exact grant.
    function grantBySignature(address patient, address professional, uint8 scope, uint64 expiry, uint64 epoch, uint256 nonce, uint64 deadline, uint8 v, bytes32 r, bytes32 s) external {
        require(deadline >= block.timestamp && epoch == consentEpoch[patient] && nonce == consentNonce[patient], "stale signature");
        require((v == 27 || v == 28) && uint256(s) <= 0x7fffffffffffffffffffffffffffffff5d576e7357a4501ddfe92f46681b20a0, "invalid signature");
        bytes32 h = keccak256(abi.encode(GRANT_TYPEHASH, patient, professional, scope, expiry, epoch, nonce, deadline));
        address recovered = ecrecover(keccak256(abi.encodePacked("\x19\x01", domainSeparator(), h)), v, r, s);
        require(recovered != address(0) && recovered == patient, "invalid signature");
        _grant(patient, professional, scope, expiry);
    }
    function revoke(address professional, uint8 scope) external {
        require(isRole(msg.sender, Role.Patient) && (scope == 1 || scope == 2), "invalid revoke");
        Grant storage g = grants[msg.sender][professional];
        if (g.epoch == consentEpoch[msg.sender]) {
            g.scopes &= ~uint32(scope);
            if (scope == 1) g.clinicalExpiry = 0; else g.pharmacyExpiry = 0;
        }
        ++consentNonce[msg.sender];
        emit AccessChanged(msg.sender, professional, scope, 0);
    }
    function revokeAll() external {
        require(isRole(msg.sender, Role.Patient), "only patient");
        ++consentNonce[msg.sender];
        emit ConsentReset(msg.sender, ++consentEpoch[msg.sender]);
    }
    function hasAccess(address patient, address professional, uint8 scope) public view returns (bool) {
        if (!isRole(patient, Role.Patient) || (scope != 1 && scope != 2)) return false;
        if (patient == professional) return true;
        if (scope == 1 && !(isRole(professional, Role.Doctor) || isRole(professional, Role.Lab))) return false;
        if (scope == 2 && !isRole(professional, Role.Pharmacy)) return false;
        return permissions(patient, professional, scope) > block.timestamp;
    }
}

contract MedicalRecords {
    IdentityGovernance public immutable identity;
    struct Record { address patient; address author; bytes32 digest; bytes32 previous; uint64 created; }
    mapping(bytes32 => Record) public records;
    mapping(address => bytes32[]) private history;
    mapping(bytes32 => bool) public superseded;
    struct Review { address[3] reviewers; uint8 approvals; uint8 objections; uint8 total; uint8 status; }
    mapping(bytes32 => Review) private reviews;
    mapping(bytes32 => mapping(address => uint8)) public votes;
    // Minimal policy metadata; instructions and clinical values stay encrypted in IPFS.
    struct TreatmentPolicy { uint16 doses; uint8 kind; bool active; bytes32 productHash; }
    mapping(bytes32 => TreatmentPolicy) public treatmentPolicies;
    mapping(bytes32 => mapping(uint16 => bool)) public doseConfirmed;
    event DoseRecorded(bytes32 indexed treatment, uint16 indexed index, bytes32 indexed record, address actor);
    event RecordRegistered(bytes32 indexed id, address indexed patient, address indexed author, bytes32 digest, bytes32 previous);
    event ReviewOpened(bytes32 indexed id, address[3] reviewers);
    event ReviewSubmitted(bytes32 indexed id, address indexed reviewer, uint8 decision, bytes32 evidence, uint8 status);
    constructor(address registry) { identity = IdentityGovernance(registry); }
    function registerRecord(bytes32 id, address patient, bytes32 digest, bytes32 previous) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) || identity.isRole(msg.sender, IdentityGovernance.Role.Lab), "clinical author only");
        require(previous == bytes32(0) || treatmentPolicies[previous].kind == 0, "use treatment version");
        _registerRecord(id, patient, digest, previous);
    }
    function registerTreatment(bytes32 id, address patient, bytes32 digest, bytes32 previous, uint8 kind, uint16 doses, bool active, bytes32 productHash) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor), "doctor only");
        require(kind >= 1 && kind <= 3 && doses > 0 && doses <= 120 && (kind == 3 ? productHash == bytes32(0) : productHash != bytes32(0)), "invalid treatment policy");
        require(previous == bytes32(0) || treatmentPolicies[previous].kind == kind, "invalid treatment version");
        _registerRecord(id, patient, digest, previous);
        treatmentPolicies[id] = TreatmentPolicy(doses, kind, active, productHash);
    }
    function registerIntake(bytes32 id, bytes32 treatment, uint16 index, bytes32 digest) external {
        TreatmentPolicy memory p = treatmentPolicies[treatment];
        address patient = records[treatment].patient;
        require(p.active && p.kind != 0 && !superseded[treatment] && index < p.doses && !doseConfirmed[treatment][index], "invalid or duplicate dose");
        if (p.kind == 2) require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor), "doctor certifies vaccine");
        else require(msg.sender == patient && identity.isRole(msg.sender, IdentityGovernance.Role.Patient), "patient confirms dose");
        doseConfirmed[treatment][index] = true;
        _registerRecord(id, patient, digest, bytes32(0));
        emit DoseRecorded(treatment, index, id, msg.sender);
    }
    function _registerRecord(bytes32 id, address patient, bytes32 digest, bytes32 previous) private {
        require(id != bytes32(0) && digest != bytes32(0) && records[id].author == address(0), "invalid record");
        require(identity.hasAccess(patient, msg.sender, 1), "access denied");
        if (previous != bytes32(0)) {
            Record memory old = records[previous];
            require(old.patient == patient && old.author == msg.sender && !superseded[previous], "invalid version");
            superseded[previous] = true;
        }
        records[id] = Record(patient, msg.sender, digest, previous, uint64(block.timestamp));
        history[patient].push(id); emit RecordRegistered(id, patient, msg.sender, digest, previous);
    }
    // Solidity read restrictions are not confidentiality: blockchain state remains inspectable.
    function getHistory(address patient) external view returns (bytes32[] memory) { return history[patient]; }
    function openReview(bytes32 id, address[3] calldata reviewers) external {
        Record memory r = records[id];
        require(r.author != address(0) && !superseded[id] && reviews[id].status == 0, "invalid review");
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) && identity.hasAccess(r.patient, msg.sender, 1), "not doctor");
        uint32[3] memory orgs;
        for (uint256 i = 0; i < 3; i++) {
            require(reviewers[i] != r.author && identity.isRole(reviewers[i], IdentityGovernance.Role.Doctor) && identity.hasAccess(r.patient, reviewers[i], 1), "invalid reviewer");
            (,uint32 org,) = identity.members(reviewers[i]); orgs[i] = org;
            for (uint256 j = 0; j < i; j++) require(reviewers[i] != reviewers[j] && orgs[i] != orgs[j], "not independent");
        }
        reviews[id].reviewers = reviewers; reviews[id].status = 1; emit ReviewOpened(id, reviewers);
    }
    // 1 approve, 2 object, 3 abstain. Wait for all 3; any objection triggers discrepancy.
    function submitReview(bytes32 id, uint8 decision, bytes32 evidence) external {
        Review storage r = reviews[id];
        require(r.status == 1 && !superseded[id] && decision >= 1 && decision <= 3 && evidence != bytes32(0), "invalid review state");
        require(identity.hasAccess(records[id].patient, msg.sender, 1) && identity.isRole(msg.sender, IdentityGovernance.Role.Doctor), "access denied");
        require(msg.sender == r.reviewers[0] || msg.sender == r.reviewers[1] || msg.sender == r.reviewers[2], "not reviewer");
        require(votes[id][msg.sender] == 0, "duplicate vote");
        votes[id][msg.sender] = decision; r.total++;
        if (decision == 1) r.approvals++; else if (decision == 2) r.objections++;
        if (r.total == 3) r.status = (r.approvals >= 2 && r.objections == 0) ? 2 : 3;
        emit ReviewSubmitted(id, msg.sender, decision, evidence, r.status);
    }
    function getReview(bytes32 id) external view returns (Review memory) { return reviews[id]; }
}

contract PharmaSafety {
    IdentityGovernance public immutable identity;
    MedicalRecords public immutable medical;
    struct Lot { string product; address owner; address pending; uint64 expiry; uint256 units; uint8 state; bytes32 root; }
    struct Prescription { address patient; address issuer; uint64 expires; uint32 authorized; uint32 remaining; bool cancelled; bytes32 productHash; }
    mapping(bytes32 => Lot) public lots;
    bytes32[] private lotIds;
    mapping(bytes32 => bytes32) public dispensationDigest;
    function dispensations(bytes32 id) external view returns (bool) { return dispensationDigest[id] != bytes32(0); }
    mapping(bytes32 => Prescription) public prescriptions;
    mapping(address => bytes32[]) private patientPrescriptions;
    event LotRegistered(bytes32 indexed id, string product, uint64 expiry, uint256 units);
    event LotSplit(bytes32 indexed parent, bytes32 indexed child, uint256 units);
    event TransferProposed(bytes32 indexed id, address indexed to);
    event TransferAccepted(bytes32 indexed id, address indexed from, address indexed to);
    event TransferCancelled(bytes32 indexed id, address indexed actor);
    event LotStatusChanged(bytes32 indexed id, uint8 state);
    event PrescriptionIssued(bytes32 indexed id, address indexed patient, address indexed issuer, uint32 quantity, uint64 expires);
    event PrescriptionCancelled(bytes32 indexed id);
    event Dispensed(bytes32 indexed id, bytes32 indexed lotId, uint256 units, bytes32 digest);
    event PrescriptionConsumed(bytes32 indexed prescription, bytes32 indexed operation, address indexed pharmacy, uint32 quantity, uint32 remaining);
    constructor(address registry, address records) { identity = IdentityGovernance(registry); medical = MedicalRecords(records); }
    function registerLot(bytes32 id, string calldata product, uint64 expiry, uint256 units) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Manufacturer), "only manufacturer");
        require(id != bytes32(0) && lots[id].owner == address(0) && bytes(product).length > 0 && bytes(product).length <= 30 && expiry > block.timestamp && units > 0 && units <= 1000000000, "invalid lot");
        lots[id] = Lot(product, msg.sender, address(0), expiry, units, 1, id); lotIds.push(id); emit LotRegistered(id, product, expiry, units);
    }
    // Flat provenance: splitting is one level deep. Root recalls affect every child in O(1).
    function splitLot(bytes32 parent, bytes32 child, uint256 units) external {
        Lot storage p = lots[parent];
        require(p.owner == msg.sender && (identity.isRole(msg.sender, IdentityGovernance.Role.Manufacturer) || identity.isRole(msg.sender, IdentityGovernance.Role.Pharmacy)), "not owner");
        require(p.root == parent && status(parent) == 1 && p.pending == address(0), "not splittable");
        require(child != bytes32(0) && lots[child].owner == address(0) && units > 0 && units <= p.units, "invalid split");
        p.units -= units;
        lots[child] = Lot(p.product, msg.sender, address(0), p.expiry, units, 1, parent);
        lotIds.push(child); emit LotRegistered(child, p.product, p.expiry, units); emit LotSplit(parent, child, units);
    }
    function proposeTransfer(bytes32 id, address to) external {
        Lot storage l = lots[id];
        require(l.owner == msg.sender && status(id) == 1 && l.pending == address(0), "not transferable");
        require(identity.isRole(to, IdentityGovernance.Role.Pharmacy) && to != msg.sender, "invalid recipient");
        l.pending = to; emit TransferProposed(id, to);
    }
    function acceptTransfer(bytes32 id) external {
        Lot storage l = lots[id];
        require(l.pending == msg.sender && identity.isRole(msg.sender, IdentityGovernance.Role.Pharmacy) && status(id) == 1, "not transferable");
        address from = l.owner; l.owner = msg.sender; l.pending = address(0); emit TransferAccepted(id, from, msg.sender);
    }
    function cancelTransfer(bytes32 id) external {
        Lot storage l = lots[id]; require(l.pending != address(0) && (msg.sender == l.owner || msg.sender == l.pending), "not cancellable");
        l.pending = address(0); emit TransferCancelled(id, msg.sender);
    }
    function setStatus(bytes32 id, uint8 state) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Authority), "only authority");
        Lot storage l = lots[id]; require(l.owner != address(0) && l.state != 3 && state >= 1 && state <= 3, "invalid state");
        l.state = state; if (state != 1) l.pending = address(0); emit LotStatusChanged(id, state);
    }
    // The prescription identifier is exactly its clinical record identifier; a record can be issued once.
    function issuePrescription(bytes32 id, string calldata product, uint32 quantity, uint64 expires) external {
        (address patient, address author, bytes32 digest,,) = medical.records(id);
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) && author == msg.sender && identity.hasAccess(patient, msg.sender, 1), "not prescriber");
        require(digest != bytes32(0) && !medical.superseded(id) && prescriptions[id].issuer == address(0), "invalid record");
        (,uint8 kind,bool active,bytes32 productHash) = medical.treatmentPolicies(id);
        require(active && (kind == 1 || kind == 2) && productHash == keccak256(bytes(product)), "not a matching treatment");
        require(bytes(product).length > 0 && bytes(product).length <= 30 && quantity > 0 && expires > block.timestamp && expires <= block.timestamp + 365 days, "invalid prescription");
        prescriptions[id] = Prescription(patient, msg.sender, expires, quantity, quantity, false, keccak256(bytes(product)));
        patientPrescriptions[patient].push(id); emit PrescriptionIssued(id, patient, msg.sender, quantity, expires);
    }
    function cancelPrescription(bytes32 id) external {
        Prescription storage p = prescriptions[id]; require(p.issuer != address(0) && msg.sender == p.issuer && identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) && !p.cancelled, "not cancellable");
        p.cancelled = true; emit PrescriptionCancelled(id);
    }
    function prescriptionActive(bytes32 id) public view returns (bool) {
        Prescription storage p = prescriptions[id];
        return p.issuer != address(0) && !p.cancelled && p.expires > block.timestamp && p.remaining > 0 && !medical.superseded(id) && identity.isRole(p.issuer, IdentityGovernance.Role.Doctor) && identity.hasAccess(p.patient, p.issuer, 1);
    }
    // No alternative unregulated dispense entrypoint: both counters are consumed in one EVM transaction.
    function dispensePrescription(bytes32 id, bytes32 lotId, bytes32 rxId, uint32 units, bytes32 digest) external {
        Lot storage l = lots[lotId]; Prescription storage p = prescriptions[rxId];
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Pharmacy) && l.owner == msg.sender && identity.hasAccess(p.patient, msg.sender, 2), "not owner pharmacy or consent");
        require(prescriptionActive(rxId) && p.productHash == keccak256(bytes(l.product)) && units > 0 && p.remaining >= units, "unsafe prescription");
        require(status(lotId) == 1 && l.pending == address(0) && l.units >= units, "unsafe lot");
        require(id != bytes32(0) && dispensationDigest[id] == bytes32(0) && digest != bytes32(0), "duplicate or invalid");
        dispensationDigest[id] = digest; p.remaining -= units; l.units -= units;
        emit Dispensed(id, lotId, units, digest); emit PrescriptionConsumed(rxId, id, msg.sender, units, p.remaining);
    }
    function getPrescriptions(address patient) external view returns (bytes32[] memory) { return patientPrescriptions[patient]; }
    function getLots() external view returns (bytes32[] memory) { return lotIds; }
    function status(bytes32 id) public view returns (uint8) {
        Lot storage l = lots[id]; if (l.owner == address(0)) return 0;
        uint8 rs = lots[l.root].state;
        if (rs == 3 || l.state == 3) return 3;
        if (rs == 2 || l.state == 2) return 2;
        if (l.expiry <= block.timestamp) return 4; if (l.units == 0) return 5; return 1;
    }
}

contract Appointments {
    IdentityGovernance public immutable identity;
    struct Appointment { address patient; address doctor; uint64 day; uint8 slot; uint8 state; }
    mapping(address => uint8) public capacity;
    mapping(address => mapping(uint64 => uint8)) public occupied;
    mapping(address => mapping(uint64 => mapping(uint8 => bool))) public busy;
    mapping(address => mapping(uint64 => mapping(uint8 => bool))) public patientBusy;
    mapping(bytes32 => Appointment) public appointments;
    bytes32[] private ids;
    event CapacityChanged(address indexed doctor, uint8 capacity);
    event AppointmentBooked(bytes32 indexed id, address indexed patient, address indexed doctor, uint64 day, uint8 slot);
    event AppointmentStatus(bytes32 indexed id, uint8 state);
    constructor(address registry) { identity = IdentityGovernance(registry); }
    function setCapacity(uint8 amount) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) && amount > 0 && amount <= 24, "invalid capacity");
        capacity[msg.sender] = amount; emit CapacityChanged(msg.sender, amount);
    }
    // A slot is one hour in UTC; capacity is a daily maximum, independent of slot index.
    function book(bytes32 id, address doctor, uint64 day, uint8 slot) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Patient) && identity.isRole(doctor, IdentityGovernance.Role.Doctor), "invalid role");
        require(id != bytes32(0) && appointments[id].state == 0 && day % 86400 == 0 && slot < 24 && day + uint64(slot)*3600 > block.timestamp, "invalid appointment");
        require(occupied[doctor][day] < capacity[doctor] && !busy[doctor][day][slot] && !patientBusy[msg.sender][day][slot], "no capacity");
        occupied[doctor][day]++; busy[doctor][day][slot] = true; patientBusy[msg.sender][day][slot] = true;
        appointments[id] = Appointment(msg.sender, doctor, day, slot, 1); ids.push(id); emit AppointmentBooked(id, msg.sender, doctor, day, slot);
    }
    function cancel(bytes32 id) external {
        Appointment storage a = appointments[id]; require(a.state == 1 && (msg.sender == a.patient || msg.sender == a.doctor), "not cancellable");
        a.state = 2; occupied[a.doctor][a.day]--; busy[a.doctor][a.day][a.slot] = false; patientBusy[a.patient][a.day][a.slot] = false; emit AppointmentStatus(id, 2);
    }
    function complete(bytes32 id) external {
        Appointment storage a = appointments[id]; require(a.state == 1 && msg.sender == a.doctor && identity.isRole(msg.sender, IdentityGovernance.Role.Doctor), "not doctor");
        require(block.timestamp >= a.day + uint64(a.slot)*3600, "appointment not started");
        a.state = 3; emit AppointmentStatus(id, 3);
    }
    function getAppointments() external view returns (bytes32[] memory) { return ids; }
}
