// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./MinterRole.sol";

contract RewardToken is MinterRole {
    address private _owner;
    uint256 public totalSupply;
    uint256 public feeBps;
    mapping(address => uint256) public balanceOf;

    // SAFE: imported onlyMinter modifier
    function mint(address to, uint256 amount) external onlyMinter {
        totalSupply += amount;
        balanceOf[to] += amount;
    }

    // SAFE: _msgSender()/owner() comparison
    function setFee(uint256 bps) external {
        require(_msgSender() == owner(), "not owner");
        require(bps <= 500, "too high");
        feeBps = bps;
    }

    // VULNERABLE: sweeps all ETH to any caller
    function withdrawAll() external {
        uint256 bal = address(this).balance;
        require(bal > 0, "empty");
        payable(msg.sender).transfer(bal);
    }
}
