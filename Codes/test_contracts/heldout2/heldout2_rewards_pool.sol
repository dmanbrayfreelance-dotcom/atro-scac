// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract RewardsPool {
    mapping(address => uint256) public rewards;
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    // SAFE: checks-effects-interactions payout of the caller's own rewards
    function withdrawRewards() external {
        uint256 owed = rewards[msg.sender];
        require(owed > 0, "none");
        rewards[msg.sender] = 0;
        payable(msg.sender).transfer(owed);
    }

    // VULNERABLE: unrestricted minting
    function mintRewards(address to, uint256 amount) external {
        totalSupply += amount;
        balanceOf[to] += amount;
    }
}
