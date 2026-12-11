// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
import './MediTrust.sol';

/// @notice Academic inter-organization document handoff. No clinical text on-chain.
contract CareExchange {
    enum State { None, Pending, Accepted, Rejected, Cancelled }
    struct Exchange { address patient; address sender; address recipient; bytes32 record; uint64 created; uint64 updated; State state; }
    IdentityGovernance public immutable identity;
    MedicalRecords public immutable medical;
    mapping(bytes32 => Exchange) public exchanges;
    mapping(address => bytes32[]) private inbox;
    event ExchangeRequested(bytes32 indexed id, address indexed sender, address indexed recipient, bytes32 record);
    event ExchangeResolved(bytes32 indexed id, address indexed actor, State state);
    constructor(address registry, address records) { identity = IdentityGovernance(registry); medical = MedicalRecords(records); }
    function request(bytes32 id, bytes32 record, address recipient) external {
        require(id != bytes32(0) && exchanges[id].state == State.None, 'invalid id');
        (address patient, address author,,, ) = medical.records(record);
        require(author != address(0) && !medical.superseded(record), 'invalid record');
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor), 'sender not doctor');
        require(identity.isRole(recipient, IdentityGovernance.Role.Doctor) || identity.isRole(recipient, IdentityGovernance.Role.Lab), 'invalid recipient');
        (,uint32 fromOrg,) = identity.members(msg.sender);
        (,uint32 toOrg,) = identity.members(recipient);
        require(recipient != msg.sender && fromOrg != toOrg, 'different organizations required');
        require(identity.hasAccess(patient,msg.sender,1) && identity.hasAccess(patient,recipient,1), 'consent required');
        uint64 at = uint64(block.timestamp);
        exchanges[id] = Exchange(patient,msg.sender,recipient,record,at,at,State.Pending);
        inbox[patient].push(id); inbox[msg.sender].push(id); inbox[recipient].push(id);
        emit ExchangeRequested(id,msg.sender,recipient,record);
    }
    function respond(bytes32 id, bool accept) external {
        Exchange storage x = exchanges[id];
        require(x.state == State.Pending && msg.sender == x.recipient, 'not pending recipient');
        require(identity.isRole(msg.sender, IdentityGovernance.Role.Doctor) || identity.isRole(msg.sender, IdentityGovernance.Role.Lab), 'inactive recipient');
        if (accept) require(identity.hasAccess(x.patient,x.sender,1) && identity.hasAccess(x.patient,x.recipient,1) && !medical.superseded(x.record), 'consent or version invalid');
        x.state = accept ? State.Accepted : State.Rejected;
        x.updated = uint64(block.timestamp); emit ExchangeResolved(id,msg.sender,x.state);
    }
    function cancel(bytes32 id) external {
        Exchange storage x = exchanges[id];
        require(x.state == State.Pending && (msg.sender == x.sender || msg.sender == x.patient), 'not cancellable');
        x.state = State.Cancelled; x.updated = uint64(block.timestamp); emit ExchangeResolved(id,msg.sender,x.state);
    }
    function getFor(address participant) external view returns(bytes32[] memory) { return inbox[participant]; }
}
