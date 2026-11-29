// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract RewardToken {
    address public admin;
    uint256 public protocolFeeBps = 100;
    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;

    constructor() {
        admin = msg.sender;
    }

    // Vulnerable: arbitrary caller can mint tokens
    function mint(address to, uint256 amount) public {
        totalSupply += amount;
        balanceOf[to] += amount;
    }

    // Vulnerable: anyone can change protocol fee
    function setFee(uint256 newFeeBps) external {
        require(newFeeBps <= 1000, "Fee too high");
        protocolFeeBps = newFeeBps;
    }
}
