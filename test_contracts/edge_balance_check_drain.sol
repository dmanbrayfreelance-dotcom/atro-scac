// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// VULNERABLE: emergencyWithdraw only checks the caller's own balance (business logic),
// not authorization, yet it sweeps the entire contract balance to the caller.
contract StakingPool {
    address public owner;
    mapping(address => uint256) public stakes;
    uint256 public totalStaked;

    constructor() { owner = msg.sender; }

    function emergencyWithdraw() external {
        require(stakes[msg.sender] > 0, "no stake");
        totalStaked = 0;
        payable(msg.sender).transfer(address(this).balance);
    }
}
