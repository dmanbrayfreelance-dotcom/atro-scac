// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// SAFE: access control enforced inside an internal helper (_checkOwner), OpenZeppelin v5 style.
contract HelperGuardedFees {
    address public owner;
    uint256 public fee;

    constructor() { owner = msg.sender; }

    function _checkOwner() internal view {
        require(msg.sender == owner, "not owner");
    }

    function setFee(uint256 newFee) external {
        _checkOwner();
        fee = newFee;
    }
}
