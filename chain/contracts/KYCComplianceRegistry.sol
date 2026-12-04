// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title KYCComplianceRegistry
 * @notice On-chain identity whitelist and Shariah/AML freeze registry for GoldPAS RWA.
 */
contract KYCComplianceRegistry {
    address public owner;
    mapping(address => bool) public authorizedOperators;

    mapping(address => bool) private _whitelisted;
    mapping(address => bool) private _frozen;
    mapping(address => bytes32) public kycDocumentHashes;
    mapping(address => uint256) public whitelistedAt;

    uint256 public totalWhitelistedAccounts;

    event OperatorUpdated(address indexed operator, bool authorized);
    event AccountWhitelisted(
        address indexed account,
        bytes32 indexed kycHash,
        address indexed operator,
        uint256 timestamp
    );
    event AccountFrozenStateChanged(
        address indexed account,
        bool frozen,
        address indexed operator,
        uint256 timestamp
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "KYCRegistry: caller is not owner");
        _;
    }

    modifier onlyOperator() {
        require(
            authorizedOperators[msg.sender] || msg.sender == owner,
            "KYCRegistry: caller is not authorized operator"
        );
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedOperators[msg.sender] = true;
        _whitelisted[msg.sender] = true;
        kycDocumentHashes[msg.sender] = sha256(bytes("GOLDPAS_RELAYER_GENESIS"));
        whitelistedAt[msg.sender] = block.timestamp;
        totalWhitelistedAccounts = 1;
    }

    function setOperator(address operator, bool authorized) external onlyOwner {
        require(operator != address(0), "KYCRegistry: zero operator address");
        authorizedOperators[operator] = authorized;
        emit OperatorUpdated(operator, authorized);
    }

    function whitelistAccount(address account, bytes32 kycHash) external onlyOperator {
        require(account != address(0), "KYCRegistry: zero account address");
        require(kycHash != bytes32(0), "KYCRegistry: empty KYC document hash");

        if (!_whitelisted[account]) {
            _whitelisted[account] = true;
            totalWhitelistedAccounts += 1;
        }
        kycDocumentHashes[account] = kycHash;
        whitelistedAt[account] = block.timestamp;

        emit AccountWhitelisted(account, kycHash, msg.sender, block.timestamp);
    }

    function setAccountFrozen(address account, bool frozen) external onlyOperator {
        require(account != address(0), "KYCRegistry: zero account address");
        _frozen[account] = frozen;
        emit AccountFrozenStateChanged(account, frozen, msg.sender, block.timestamp);
    }

    function isWhitelisted(address account) external view returns (bool) {
        return _whitelisted[account];
    }

    function isFrozen(address account) external view returns (bool) {
        return _frozen[account];
    }

    function isCompliant(address account) external view returns (bool) {
        return _whitelisted[account] && !_frozen[account];
    }
}
