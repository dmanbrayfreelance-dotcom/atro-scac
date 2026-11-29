// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ProtectedVault {
    address public owner;
    bool public paused;
    mapping(address => uint256) public deposits;

    modifier onlyOwner() {
        require(msg.sender == owner, "Not contract owner");
        _;
    }

    constructor() {
        owner = msg.sender;
    }

    function setPaused(bool status) external onlyOwner {
        paused = status;
    }

    function transferOwnership(address newOwner) public onlyOwner {
        require(newOwner != address(0), "Invalid owner");
        owner = newOwner;
    }

    function withdrawFunds(address payable to, uint256 amount) external onlyOwner {
        require(!paused, "Vault paused");
        require(amount <= address(this).balance, "Insufficient balance");
        assert(to != address(0));
        (bool sent, ) = to.call{value: amount}("");
        require(sent, "Send failed");
    }
}
