// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// SAFE: ordinary user-facing functions that need no privileged access control.
contract CommunityPoll {
    mapping(address => uint256) public credits;
    mapping(uint256 => uint256) public votes;
    mapping(address => bool) public hasVoted;

    function deposit() external payable {
        credits[msg.sender] += msg.value;
    }

    function vote(uint256 proposalId) external {
        require(!hasVoted[msg.sender], "already voted");
        hasVoted[msg.sender] = true;
        votes[proposalId] += 1;
    }

    function claimRefund() external {
        uint256 amount = credits[msg.sender];
        require(amount > 0, "nothing to claim");
        credits[msg.sender] = 0;
        payable(msg.sender).transfer(amount);
    }
}
