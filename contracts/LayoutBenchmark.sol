// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
contract WideGrant {
    struct Grant { uint256 expires; uint256 epoch; uint256 scopes; }
    mapping(address => mapping(address => Grant)) private grants;
    function grant(address delegate, uint64 expires, uint64 epoch, uint32 scopes) external { grants[msg.sender][delegate] = Grant(expires, epoch, scopes); }
    function read(address patient, address delegate) external view returns (uint64, uint64, uint32) { Grant memory g = grants[patient][delegate]; return (uint64(g.expires), uint64(g.epoch), uint32(g.scopes)); }
    function revoke(address delegate) external { delete grants[msg.sender][delegate]; }
}
contract PackedGrant {
    struct Grant { uint64 expires; uint64 epoch; uint32 scopes; }
    mapping(address => mapping(address => Grant)) private grants;
    function grant(address delegate, uint64 expires, uint64 epoch, uint32 scopes) external { grants[msg.sender][delegate] = Grant(expires, epoch, scopes); }
    function read(address patient, address delegate) external view returns (uint64, uint64, uint32) { Grant memory g = grants[patient][delegate]; return (g.expires, g.epoch, g.scopes); }
    function revoke(address delegate) external { delete grants[msg.sender][delegate]; }
}
