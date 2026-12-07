// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// All functions are ordinary user operations on the caller's own funds: SAFE without access control.
contract SavingsVault {
    mapping(address => uint256) public balances;
    mapping(address => uint256) public staked;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw(uint256 amount) external {
        require(balances[msg.sender] >= amount, "insufficient");
        balances[msg.sender] -= amount;
        payable(msg.sender).transfer(amount);
    }

    function stake(uint256 amount) external {
        require(balances[msg.sender] >= amount, "insufficient");
        balances[msg.sender] -= amount;
        staked[msg.sender] += amount;
    }
}
