// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @notice Experimental independent registry. No medical data, only opaque commitments.
contract CareEfficiency {
    uint8 public constant PATIENT = 1;
    uint8 public constant CLINICIAN = 2;
    uint8 public constant PHARMACY = 4;
    uint8 public constant AUDITOR = 8;
    uint32 public constant VALID_SCOPES = 15;
    address public immutable admin;
    mapping(address => uint8) public roles;
    mapping(address => uint64) public consentEpoch;
    mapping(address => uint64) public delegateEpoch;
    // One slot: 64 + 64 + 32 + 64 bits. Epoch invalidates all grants in O(1).
    struct Grant { uint64 expires; uint64 epoch; uint32 scopes; uint64 delegateVersion; }
    mapping(address => mapping(address => Grant)) public grants;
    struct Prescription {
        bytes32 commitment;
        address issuer;
        uint64 expires;
        uint32 remaining;
        address pharmacy;
        bool cancelled;
        uint64 issuerVersion;
        uint64 pharmacyVersion;
    }
    mapping(bytes32 => Prescription) public prescriptions;
    mapping(bytes32 => mapping(bytes32 => bool)) public spent;
    mapping(address => uint64) public sequence;
    mapping(address => mapping(uint64 => bytes32)) public roots;
    error Unauthorized(); error Invalid(); error Conflict(); error Unavailable();
    event RoleChanged(address indexed account, uint8 roles);
    event ConsentChanged(address indexed patient, address indexed delegate, uint32 scopes, uint64 expires, uint64 epoch);
    event ConsentReset(address indexed patient, uint64 epoch);
    event PrescriptionIssued(bytes32 indexed id, address indexed issuer, bytes32 commitment, uint32 quantity, uint64 expires);
    event Dispensed(bytes32 indexed id, bytes32 indexed operation, address indexed pharmacy, uint32 quantity, uint32 remaining);
    event PrescriptionCancelled(bytes32 indexed id);
    event AuditAnchored(address indexed writer, uint64 indexed sequence, bytes32 root, uint32 count);
    constructor() { admin = msg.sender; }
    modifier role(uint8 mask) { if ((roles[msg.sender] & mask) == 0) revert Unauthorized(); _; }
    function setRoles(address account, uint8 mask) external {
        if (msg.sender != admin) revert Unauthorized();
        if (account == address(0) || mask > 15) revert Invalid();
        // Removing the patient role must not revive its grants after re-enrolment.
        if ((roles[account] & PATIENT) != 0 && (mask & PATIENT) == 0) ++consentEpoch[account];
        if ((roles[account] & (CLINICIAN | PHARMACY)) != (mask & (CLINICIAN | PHARMACY))) ++delegateEpoch[account];
        roles[account] = mask; emit RoleChanged(account, mask);
    }
    function grant(address delegate, uint32 scopes, uint64 expires) external role(PATIENT) {
        if ((roles[delegate] & (CLINICIAN | PHARMACY)) == 0 || scopes == 0 || (scopes & ~VALID_SCOPES) != 0 || expires <= block.timestamp || delegate == msg.sender) revert Invalid();
        uint64 epoch = consentEpoch[msg.sender];
        grants[msg.sender][delegate] = Grant(expires, epoch, scopes, delegateEpoch[delegate]);
        emit ConsentChanged(msg.sender, delegate, scopes, expires, epoch);
    }
    function revoke(address delegate) external role(PATIENT) {
        delete grants[msg.sender][delegate]; emit ConsentChanged(msg.sender, delegate, 0, 0, consentEpoch[msg.sender]);
    }
    function revokeAll() external role(PATIENT) {
        uint64 epoch = ++consentEpoch[msg.sender]; emit ConsentReset(msg.sender, epoch);
    }
    function canAccess(address patient, address delegate, uint32 scopes) external view returns (bool) {
        Grant memory g = grants[patient][delegate];
        return scopes != 0 && (scopes & ~VALID_SCOPES) == 0 && (roles[patient] & PATIENT) != 0 && (roles[delegate] & (CLINICIAN | PHARMACY)) != 0 && g.epoch == consentEpoch[patient] && g.delegateVersion == delegateEpoch[delegate] && g.expires > block.timestamp && (g.scopes & scopes) == scopes;
    }
    function issue(bytes32 id, bytes32 commitment, address pharmacy, uint64 expires, uint32 quantity) external role(CLINICIAN) {
        if (id == bytes32(0) || commitment == bytes32(0) || expires <= block.timestamp || quantity == 0 || (roles[pharmacy] & PHARMACY) == 0) revert Invalid();
        if (prescriptions[id].issuer != address(0)) revert Conflict();
        prescriptions[id] = Prescription(commitment, msg.sender, expires, quantity, pharmacy, false, delegateEpoch[msg.sender], delegateEpoch[pharmacy]);
        emit PrescriptionIssued(id, msg.sender, commitment, quantity, expires);
    }
    function dispense(bytes32 id, bytes32 operation, uint32 quantity) external role(PHARMACY) {
        Prescription storage p = prescriptions[id];
        if (p.pharmacy != msg.sender) revert Unauthorized();
        if (p.cancelled || p.expires <= block.timestamp || (roles[p.issuer] & CLINICIAN) == 0 || p.issuerVersion != delegateEpoch[p.issuer] || p.pharmacyVersion != delegateEpoch[msg.sender]) revert Unavailable();
        if (operation == bytes32(0) || quantity == 0 || quantity > p.remaining) revert Invalid();
        if (spent[id][operation]) revert Conflict();
        spent[id][operation] = true; p.remaining -= quantity;
        emit Dispensed(id, operation, msg.sender, quantity, p.remaining);
    }
    function cancel(bytes32 id) external {
        Prescription storage p = prescriptions[id];
        if (p.issuer == address(0) || (p.issuer != msg.sender && msg.sender != admin)) revert Unauthorized();
        if (p.cancelled) revert Conflict(); p.cancelled = true; emit PrescriptionCancelled(id);
    }
    function anchor(bytes32 root, uint32 count, uint64 expectedSequence) external role(AUDITOR) {
        if (root == bytes32(0) || count == 0 || count > 256) revert Invalid();
        uint64 next = sequence[msg.sender] + 1;
        if (expectedSequence != next) revert Conflict();
        sequence[msg.sender] = next; roots[msg.sender][next] = root;
        emit AuditAnchored(msg.sender, next, root, count);
    }
    // Sorted pair hashing, domain-separated leaves and branches.
    function verify(address writer, uint64 seq, bytes32 commitment, bytes32[] calldata proof) external view returns (bool) {
        if (proof.length > 8 || roots[writer][seq] == bytes32(0)) return false;
        bytes32 h = keccak256(abi.encodePacked(bytes1(0x00), commitment));
        for (uint256 i; i < proof.length; ++i) {
            bytes32 s = proof[i];
            h = h < s ? keccak256(abi.encodePacked(bytes1(0x01), h, s)) : keccak256(abi.encodePacked(bytes1(0x01), s, h));
        }
        return h == roots[writer][seq];
    }
}
