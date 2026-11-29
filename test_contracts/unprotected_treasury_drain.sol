// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract CommunityTreasury {
    address public treasurer;
    mapping(address => uint256) public balances;

    constructor() {
        treasurer = msg.sender;
    }

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    // Vulnerable: anyone can drain contract ETH balance
    function withdraw(address payable recipient, uint256 amount) external {
        require(amount <= address(this).balance, "Insufficient treasury balance");
        (bool ok, ) = recipient.call{value: amount}("");
        require(ok, "Transfer failed");
    }
}
