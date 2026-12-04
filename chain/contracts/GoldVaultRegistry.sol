// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title GoldVaultRegistry
 * @notice Proof-of-Reserve physical bullion custody ledger tracking Checker-verified gold bars.
 */
contract GoldVaultRegistry {
    struct GoldBarRecord {
        bytes32 barId;
        string serialNumber;
        uint256 fineWeightMilligrams;
        bytes32 assayHash;
        address verifiedBy;
        uint256 verifiedAt;
        bool exists;
    }

    address public owner;
    mapping(address => bool) public authorizedOperators;

    uint256 public totalVerifiedMilligrams;
    uint256 public totalVerifiedBars;

    mapping(bytes32 => GoldBarRecord) private _bars;
    bytes32[] private _barIds;

    event OperatorUpdated(address indexed operator, bool authorized);
    event GoldBarVerified(
        bytes32 indexed barId,
        string serialNumber,
        uint256 fineWeightMilligrams,
        bytes32 indexed assayHash,
        address indexed verifiedBy,
        uint256 timestamp
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "GoldVaultRegistry: caller is not owner");
        _;
    }

    modifier onlyOperator() {
        require(
            authorizedOperators[msg.sender] || msg.sender == owner,
            "GoldVaultRegistry: caller is not authorized operator"
        );
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedOperators[msg.sender] = true;
    }

    function setOperator(address operator, bool authorized) external onlyOwner {
        require(operator != address(0), "GoldVaultRegistry: zero operator address");
        authorizedOperators[operator] = authorized;
        emit OperatorUpdated(operator, authorized);
    }

    function computeBarId(string calldata serialNumber) public pure returns (bytes32) {
        return sha256(bytes(serialNumber));
    }

    function registerVerifiedBar(
        string calldata serialNumber,
        uint256 fineWeightMilligrams,
        bytes32 assayHash
    ) external onlyOperator returns (bytes32) {
        require(bytes(serialNumber).length > 0, "GoldVaultRegistry: empty serial number");
        require(fineWeightMilligrams > 0, "GoldVaultRegistry: fine weight must be positive");
        require(assayHash != bytes32(0), "GoldVaultRegistry: empty assay hash");

        bytes32 barId = sha256(bytes(serialNumber));

        if (_bars[barId].exists) {
            require(
                _bars[barId].fineWeightMilligrams == fineWeightMilligrams,
                "GoldVaultRegistry: bar already registered with different weight"
            );
            _bars[barId].assayHash = assayHash;
            _bars[barId].verifiedBy = msg.sender;
            _bars[barId].verifiedAt = block.timestamp;
            emit GoldBarVerified(
                barId,
                serialNumber,
                fineWeightMilligrams,
                assayHash,
                msg.sender,
                block.timestamp
            );
            return barId;
        }

        _bars[barId] = GoldBarRecord({
            barId: barId,
            serialNumber: serialNumber,
            fineWeightMilligrams: fineWeightMilligrams,
            assayHash: assayHash,
            verifiedBy: msg.sender,
            verifiedAt: block.timestamp,
            exists: true
        });
        _barIds.push(barId);

        totalVerifiedMilligrams += fineWeightMilligrams;
        totalVerifiedBars += 1;

        emit GoldBarVerified(
            barId,
            serialNumber,
            fineWeightMilligrams,
            assayHash,
            msg.sender,
            block.timestamp
        );
        return barId;
    }

    function totalVerifiedFineGoldMg() external view returns (uint256) {
        return totalVerifiedMilligrams;
    }

    function isBarVerified(bytes32 barId) external view returns (bool) {
        return _bars[barId].exists;
    }

    function getBarFineWeightMg(bytes32 barId) external view returns (uint256) {
        return _bars[barId].fineWeightMilligrams;
    }

    function getBar(bytes32 barId) external view returns (GoldBarRecord memory) {
        require(_bars[barId].exists, "GoldVaultRegistry: bar not found");
        return _bars[barId];
    }

    function getBarCount() external view returns (uint256) {
        return _barIds.length;
    }

    function getBarIdAt(uint256 index) external view returns (bytes32) {
        require(index < _barIds.length, "GoldVaultRegistry: index out of bounds");
        return _barIds[index];
    }
}
