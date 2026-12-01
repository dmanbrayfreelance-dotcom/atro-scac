// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// SAFE: access control implemented with a modifier that uses if/revert + custom error
contract ModifierIfRevertVault {
    address public owner;
    uint256 public reserve;
    error NotOwner();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor() { owner = msg.sender; }

    function transferOwnership(address newOwner) public onlyOwner {
        require(newOwner != address(0), "zero address");
        owner = newOwner;
    }

    function withdraw(uint256 amount) external onlyOwner {
        require(amount <= address(this).balance, "insufficient");
        reserve -= amount;
        payable(owner).transfer(amount);
    }
}
