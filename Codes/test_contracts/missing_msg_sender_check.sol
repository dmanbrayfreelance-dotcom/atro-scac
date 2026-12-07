// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract OwnershipManager {
    address public owner;
    event OwnershipChanged(address indexed previousOwner, address indexed newOwner);

    constructor() {
        owner = msg.sender;
    }

    // Vulnerable: checks zero address, but omits msg.sender == owner
    function transferOwnership(address newOwner) public {
        require(newOwner != address(0), "Zero address not allowed");
        emit OwnershipChanged(owner, newOwner);
        owner = newOwner;
    }
}
