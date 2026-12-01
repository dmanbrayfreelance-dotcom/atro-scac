// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract AgentEscrow {
    address public agent;
    address payable public depositor;
    address payable public beneficiary;
    uint256 public held;
    bool public closed;

    modifier onlyAgent() {
        require(msg.sender == agent, "agent only");
        _;
    }

    constructor(address payable _depositor, address payable _beneficiary) payable {
        agent = msg.sender; depositor = _depositor; beneficiary = _beneficiary; held = msg.value;
    }

    // SAFE: agent-only refund
    function refundDeposit() external onlyAgent {
        require(!closed, "closed");
        closed = true;
        (bool ok, ) = depositor.call{value: held}("");
        require(ok, "refund failed");
    }

    // VULNERABLE: anyone can trigger payout
    function releasePayment() external {
        require(!closed, "closed");
        closed = true;
        (bool ok, ) = beneficiary.call{value: held}("");
        require(ok, "release failed");
    }
}
