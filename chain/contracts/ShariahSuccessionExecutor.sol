// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface ISuccessionKYCRegistry {
    function isFrozen(address account) external view returns (bool);
}

interface ISuccessionGoldToken {
    function executeEstateSplit(
        address deceased,
        address[] calldata heirs,
        uint256[] calldata shareBps,
        bytes32 caseHash
    ) external returns (uint256 totalDistributedWei, uint256[] memory amountsWei);
}

/**
 * @title ShariahSuccessionExecutor
 * @notice Executes atomic Islamic Faraid inheritance distribution (10,000 BPS) across legal heirs
 *         once a deceased investor's wallet has been frozen and verified via NADRA FRC + Death Cert.
 */
contract ShariahSuccessionExecutor {
    uint256 public constant TOTAL_BPS = 10000;

    struct SuccessionRecord {
        bytes32 caseHash;
        address deceased;
        uint256 estateDistributedWei;
        uint256 heirsCount;
        address executedBy;
        uint256 executedAt;
        bool executed;
    }

    address public owner;
    ISuccessionKYCRegistry public immutable kycRegistry;
    ISuccessionGoldToken public immutable igldToken;

    mapping(address => bool) public authorizedOperators;
    mapping(bytes32 => SuccessionRecord) public successionRecords;
    uint256 public totalExecutedCases;

    event OperatorUpdated(address indexed operator, bool authorized);
    event HeirShareAllocated(
        bytes32 indexed caseHash,
        address indexed deceased,
        address indexed heir,
        uint256 shareBps,
        uint256 amountWei
    );
    event SuccessionExecuted(
        bytes32 indexed caseHash,
        address indexed deceased,
        uint256 totalDistributedWei,
        address[] heirs,
        uint256[] shareBps,
        address indexed executedBy,
        uint256 timestamp
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "SuccessionExecutor: caller is not owner");
        _;
    }

    modifier onlyOperator() {
        require(
            authorizedOperators[msg.sender] || msg.sender == owner,
            "SuccessionExecutor: caller is not authorized operator"
        );
        _;
    }

    constructor(address kycRegistryAddress, address igldTokenAddress) {
        require(kycRegistryAddress != address(0), "SuccessionExecutor: zero KYC registry");
        require(igldTokenAddress != address(0), "SuccessionExecutor: zero IGLD token");
        owner = msg.sender;
        authorizedOperators[msg.sender] = true;
        kycRegistry = ISuccessionKYCRegistry(kycRegistryAddress);
        igldToken = ISuccessionGoldToken(igldTokenAddress);
    }

    function setOperator(address operator, bool authorized) external onlyOwner {
        require(operator != address(0), "SuccessionExecutor: zero operator address");
        authorizedOperators[operator] = authorized;
        emit OperatorUpdated(operator, authorized);
    }

    function executeSuccession(
        address deceased,
        address[] calldata heirs,
        uint256[] calldata shareBps,
        bytes32 caseHash
    ) external onlyOperator {
        require(deceased != address(0), "SuccessionExecutor: zero deceased address");
        require(heirs.length > 0, "SuccessionExecutor: at least one heir required");
        require(
            heirs.length == shareBps.length,
            "SuccessionExecutor: heirs and shareBps length mismatch"
        );
        require(caseHash != bytes32(0), "SuccessionExecutor: empty case hash");
        require(
            !successionRecords[caseHash].executed,
            "SuccessionExecutor: succession case already executed"
        );
        require(
            kycRegistry.isFrozen(deceased),
            "SuccessionExecutor: deceased account must be frozen before succession"
        );

        uint256 bpsSum = 0;
        for (uint256 i = 0; i < heirs.length; i++) {
            require(heirs[i] != address(0), "SuccessionExecutor: zero heir address");
            require(heirs[i] != deceased, "SuccessionExecutor: deceased cannot inherit own estate");
            require(shareBps[i] > 0, "SuccessionExecutor: heir share must be positive");
            bpsSum += shareBps[i];
        }
        require(bpsSum == TOTAL_BPS, "SuccessionExecutor: Faraid shares must sum to 10000 bps");

        (uint256 totalDistributedWei, uint256[] memory amountsWei) = igldToken.executeEstateSplit(
            deceased,
            heirs,
            shareBps,
            caseHash
        );

        successionRecords[caseHash] = SuccessionRecord({
            caseHash: caseHash,
            deceased: deceased,
            estateDistributedWei: totalDistributedWei,
            heirsCount: heirs.length,
            executedBy: msg.sender,
            executedAt: block.timestamp,
            executed: true
        });
        totalExecutedCases += 1;

        for (uint256 i = 0; i < heirs.length; i++) {
            emit HeirShareAllocated(caseHash, deceased, heirs[i], shareBps[i], amountsWei[i]);
        }

        emit SuccessionExecuted(
            caseHash,
            deceased,
            totalDistributedWei,
            heirs,
            shareBps,
            msg.sender,
            block.timestamp
        );
    }

    function isCaseExecuted(bytes32 caseHash) external view returns (bool) {
        return successionRecords[caseHash].executed;
    }
}
