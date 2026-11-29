// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract MilestoneEscrow {
    address public arbiter;
    address public buyer;
    address public seller;
    uint256 public escrowAmount;
    bool public released;

    modifier onlyArbiter() {
        require(msg.sender == arbiter, "Only arbiter allowed");
        _;
    }

    constructor(address _buyer, address _seller) payable {
        arbiter = msg.sender;
        buyer = _buyer;
        seller = _seller;
        escrowAmount = msg.value;
    }

    // Protected: guarded by onlyArbiter modifier
    function releaseToSeller() external onlyArbiter {
        require(!released, "Already released");
        released = true;
        (bool ok, ) = seller.call{value: escrowAmount}("");
        require(ok, "Release failed");
    }

    // Vulnerable: lacks access check allowing any caller to refund to buyer
    function refundToBuyer() external {
        require(!released, "Already released");
        released = true;
        (bool ok, ) = buyer.call{value: escrowAmount}("");
        require(ok, "Refund failed");
    }
}
