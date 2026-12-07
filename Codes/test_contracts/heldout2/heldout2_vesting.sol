// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract LinearVesting {
    address public owner;
    address payable public beneficiary;
    uint256 public released;
    uint256 public start;
    uint256 public duration;
    error NotOwner();

    // SAFE by design: anyone may trigger release, funds always go to the beneficiary
    function release() external {
        uint256 amount = vested() - released;
        released += amount;
        beneficiary.transfer(amount);
    }

    // SAFE: custom-error owner check using _msgSender()
    function transferOwnership(address newOwner) external {
        if (_msgSender() != owner) revert NotOwner();
        owner = newOwner;
    }

    function vested() public view returns (uint256) {
        return address(this).balance + released;
    }

    function _msgSender() internal view returns (address) { return msg.sender; }
}
