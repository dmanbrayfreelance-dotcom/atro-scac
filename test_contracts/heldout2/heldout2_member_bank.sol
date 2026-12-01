// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract MemberBank {
    address public owner;
    mapping(address => uint256) private ledger;

    modifier onlyOwner() {
        require(msg.sender == owner, "owner");
        _;
    }

    constructor() { owner = msg.sender; }

    function deposit() external payable {
        ledger[msg.sender] += msg.value;
    }

    // SAFE: member sends their OWN balance to any address
    function withdrawTo(address payable to, uint256 amt) external {
        require(ledger[msg.sender] >= amt, "balance");
        ledger[msg.sender] -= amt;
        (bool ok, ) = to.call{value: amt}("");
        require(ok, "send");
    }

    // VULNERABLE: anyone can sweep the whole bank
    function sweep(address payable to) external {
        to.transfer(address(this).balance);
    }

    // SAFE: owner-only emergency exit
    function emergencyWithdraw() external onlyOwner {
        payable(owner).transfer(address(this).balance);
    }
}
