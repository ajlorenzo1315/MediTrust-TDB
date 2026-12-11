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
    mapping(address => mapping(address => mapping(uint8 => uint64))) public permissions;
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
    function grant(address professional, uint8 scope, uint64 expiry) external {
        require(isRole(msg.sender, Role.Patient), "only patient");
        require(scope == 1 || scope == 2, "invalid scope");
        require(expiry > block.timestamp && expiry <= block.timestamp + 365 days, "invalid expiry");
        if (scope == 1) require(isRole(professional, Role.Doctor) || isRole(professional, Role.Lab), "clinical role");
        else require(isRole(professional, Role.Pharmacy), "pharmacy role");
        permissions[msg.sender][professional][scope] = expiry;
        emit AccessChanged(msg.sender, professional, scope, expiry);
    }
    function revoke(address professional, uint8 scope) external {
        require(isRole(msg.sender, Role.Patient), "only patient");
        permissions[msg.sender][professional][scope] = 0; emit AccessChanged(msg.sender, professional, scope, 0);
    }
    function hasAccess(address patient, address professional, uint8 scope) public view returns (bool) {
        if (!isRole(patient, Role.Patient)) return false;
        if (patient == professional) return true;
        if (scope == 1 && !(isRole(professional, Role.Doctor) || isRole(professional, Role.Lab))) return false;
        if (scope == 2 && !isRole(professional, Role.Pharmacy)) return false;
        return (scope == 1 || scope == 2) && permissions[patient][professional][scope] > block.timestamp;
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
    event RecordRegistered(bytes32 indexed id, address indexed patient, address indexed author, bytes32 digest, bytes32 previous);
    event ReviewOpened(bytes32 indexed id, address[3] reviewers);
    event ReviewSubmitted(bytes32 indexed id, address indexed reviewer, uint8 decision, bytes32 evidence, uint8 status);
    constructor(address registry) { identity = IdentityGovernance(registry); }
    function registerRecord(bytes32 id, address patient, bytes32 digest, bytes32 previous) external {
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
    struct Lot { string product; address owner; address pending; uint64 expiry; uint256 units; uint8 state; }
    mapping(bytes32 => Lot) public lots;
    bytes32[] private lotIds;
    mapping(bytes32 => bool) public dispensations;
    event LotRegistered(bytes32 indexed id, string product, uint64 expiry, uint256 units);
    event TransferProposed(bytes32 indexed id, address indexed to);
    event TransferAccepted(bytes32 indexed id, address indexed from, address indexed to);
    event LotStatusChanged(bytes32 indexed id, uint8 state);
    event Dispensed(bytes32 indexed id, bytes32 indexed lotId, uint256 units, bytes32 digest);
    constructor(address registry) { identity = IdentityGovernance(registry); }
    function registerLot(bytes32 id, string calldata product, uint64 expiry, uint256 units) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Manufacturer), "only manufacturer");
        require(id != bytes32(0) && lots[id].owner == address(0) && bytes(product).length > 0 && expiry > block.timestamp && units > 0, "invalid lot");
        lots[id] = Lot(product, msg.sender, address(0), expiry, units, 1); lotIds.push(id); emit LotRegistered(id, product, expiry, units);
    }
    function proposeTransfer(bytes32 id, address to) external {
        Lot storage l = lots[id];
        require(l.owner == msg.sender && l.state == 1 && l.expiry > block.timestamp, "not transferable");
        require(identity.isRole(to, IdentityGovernance.Role.Pharmacy) && to != msg.sender, "invalid recipient");
        l.pending = to; emit TransferProposed(id, to);
    }
    function acceptTransfer(bytes32 id) external {
        Lot storage l = lots[id];
        require(l.pending == msg.sender && identity.isRole(msg.sender, IdentityGovernance.Role.Pharmacy) && l.state == 1 && l.expiry > block.timestamp, "not transferable");
        address from = l.owner; l.owner = msg.sender; l.pending = address(0); emit TransferAccepted(id, from, msg.sender);
    }
    // 1 active, 2 blocked, 3 recalled. Recall is terminal. Expired is derived from timestamp.
    function setStatus(bytes32 id, uint8 state) external {
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Authority), "only authority");
        Lot storage l = lots[id]; require(l.owner != address(0) && l.state != 3 && state >= 1 && state <= 3, "invalid state");
        l.state = state; if (state != 1) l.pending = address(0); emit LotStatusChanged(id, state);
    }
    function dispense(bytes32 id, bytes32 lotId, uint256 units, bytes32 digest) external {
        Lot storage l = lots[lotId];
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Pharmacy) && l.owner == msg.sender, "not owner pharmacy");
        require(l.state == 1 && l.expiry > block.timestamp && units > 0 && l.units >= units, "unsafe lot");
        require(id != bytes32(0) && !dispensations[id] && digest != bytes32(0), "duplicate or invalid");
        dispensations[id] = true; l.units -= units; emit Dispensed(id, lotId, units, digest);
    }
    function getLots() external view returns (bytes32[] memory) { return lotIds; }
    function status(bytes32 id) external view returns (uint8) {
        Lot memory l = lots[id]; if (l.state != 1) return l.state;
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
