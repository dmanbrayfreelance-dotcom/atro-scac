// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract GovernanceConfig {
    address public governor;
    uint256 public quorumThreshold;

    error UnauthorizedCaller(address caller);
    error InvalidThreshold(uint256 value);

    constructor(uint256 initialQuorum) {
        governor = msg.sender;
        quorumThreshold = initialQuorum;
    }

    // Protected using explicit IF + REVERT check instead of a modifier
    function setQuorumThreshold(uint256 newThreshold) external {
        if (msg.sender != governor) {
            revert UnauthorizedCaller(msg.sender);
        }
        if (newThreshold == 0) {
            revert InvalidThreshold(newThreshold);
        }
        quorumThreshold = newThreshold;
    }
}
