// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";

contract LegacyProxy is Ownable {
    address public implementation;
    bool public paused;
    error Unauthorized();

    // VULNERABLE: unprotected upgrade
    function upgradeTo(address newImpl) external {
        require(newImpl != address(0), "zero");
        implementation = newImpl;
    }

    // SAFE: inline if/revert owner check
    function kill() external {
        if (msg.sender != owner()) revert Unauthorized();
        selfdestruct(payable(msg.sender));
    }

    // SAFE: imported onlyOwner
    function unpause() external onlyOwner {
        paused = false;
    }
}
