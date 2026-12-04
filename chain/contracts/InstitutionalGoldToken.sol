// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IKYCComplianceRegistry {
    function isWhitelisted(address account) external view returns (bool);
    function isFrozen(address account) external view returns (bool);
    function isCompliant(address account) external view returns (bool);
}

interface IGoldVaultRegistry {
    function isBarVerified(bytes32 barId) external view returns (bool);
    function getBarFineWeightMg(bytes32 barId) external view returns (uint256);
    function totalVerifiedMilligrams() external view returns (uint256);
}

/**
 * @title InstitutionalGoldToken
 * @notice 1:1 physical gold-backed ERC-20 token (1 IGLD = 1e18 wei = 1.0000g 999.9 fine gold).
 *         Enforces KYC compliance, account freeze checks, vault Proof-of-Reserve parity,
 *         custodial relayer settlement, PKR redemption burns, and Faraid estate splits.
 */
contract InstitutionalGoldToken {
    string public constant name = "Institutional Gold Token";
    string public constant symbol = "IGLD";
    uint8 public constant decimals = 18;
    uint256 public constant WEI_PER_MILLIGRAM = 1e15;
    uint256 public constant TOTAL_BPS = 10000;

    address public owner;
    IKYCComplianceRegistry public immutable kycRegistry;
    IGoldVaultRegistry public immutable vaultRegistry;
    address public successionExecutor;

    mapping(address => bool) public authorizedOperators;

    uint256 private _totalSupply;
    mapping(address => uint256) private _balances;
    mapping(address => mapping(address => uint256)) private _allowances;

    mapping(bytes32 => uint256) public mintedAgainstBarWei;
    mapping(bytes32 => bool) public redeemedVouchers;
    uint256 public totalBurnedWei;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event OperatorUpdated(address indexed operator, bool authorized);
    event SuccessionExecutorUpdated(address indexed executor);
    event GoldMintedAgainstBar(
        bytes32 indexed barId,
        address indexed to,
        uint256 amountWei,
        address indexed operator,
        uint256 timestamp
    );
    event GoldBurnedForRedemption(
        address indexed account,
        uint256 amountWei,
        string voucherNumber,
        address indexed operator,
        uint256 timestamp
    );
    event EstateDistributed(
        bytes32 indexed caseHash,
        address indexed deceased,
        uint256 totalDistributedWei,
        uint256 heirsCount
    );

    modifier onlyOwner() {
        require(msg.sender == owner, "IGLD: caller is not owner");
        _;
    }

    modifier onlyOperator() {
        require(
            authorizedOperators[msg.sender] || msg.sender == owner,
            "IGLD: caller is not authorized operator"
        );
        _;
    }

    constructor(address kycRegistryAddress, address vaultRegistryAddress) {
        require(kycRegistryAddress != address(0), "IGLD: zero KYC registry");
        require(vaultRegistryAddress != address(0), "IGLD: zero vault registry");
        owner = msg.sender;
        authorizedOperators[msg.sender] = true;
        kycRegistry = IKYCComplianceRegistry(kycRegistryAddress);
        vaultRegistry = IGoldVaultRegistry(vaultRegistryAddress);
    }

    function setOperator(address operator, bool authorized) external onlyOwner {
        require(operator != address(0), "IGLD: zero operator address");
        authorizedOperators[operator] = authorized;
        emit OperatorUpdated(operator, authorized);
    }

    function setSuccessionExecutor(address executor) external onlyOwner {
        require(executor != address(0), "IGLD: zero executor address");
        successionExecutor = executor;
        emit SuccessionExecutorUpdated(executor);
    }

    function totalSupply() external view returns (uint256) {
        return _totalSupply;
    }

    function balanceOf(address account) external view returns (uint256) {
        return _balances[account];
    }

    function allowance(address tokenOwner, address spender) external view returns (uint256) {
        return _allowances[tokenOwner][spender];
    }

    function approve(address spender, uint256 amountWei) external returns (bool) {
        require(spender != address(0), "IGLD: approve to zero address");
        require(!kycRegistry.isFrozen(msg.sender), "IGLD: owner account is frozen");
        _allowances[msg.sender][spender] = amountWei;
        emit Approval(msg.sender, spender, amountWei);
        return true;
    }

    function transfer(address to, uint256 amountWei) external returns (bool) {
        _transferCompliant(msg.sender, to, amountWei);
        return true;
    }

    function transferFrom(
        address from,
        address to,
        uint256 amountWei
    ) external returns (bool) {
        if (!authorizedOperators[msg.sender] && msg.sender != owner) {
            uint256 currentAllowance = _allowances[from][msg.sender];
            require(currentAllowance >= amountWei, "IGLD: insufficient allowance");
            if (currentAllowance != type(uint256).max) {
                unchecked {
                    _allowances[from][msg.sender] = currentAllowance - amountWei;
                }
            }
        }
        _transferCompliant(from, to, amountWei);
        return true;
    }

    function mintAgainstBar(
        bytes32 barId,
        address to,
        uint256 amountWei
    ) external onlyOperator {
        require(to != address(0), "IGLD: mint to zero address");
        require(amountWei > 0, "IGLD: mint amount must be positive");
        require(!kycRegistry.isFrozen(to), "IGLD: recipient account is frozen");
        require(kycRegistry.isWhitelisted(to), "IGLD: recipient not KYC whitelisted");
        require(vaultRegistry.isBarVerified(barId), "IGLD: gold bar not verified in vault");

        uint256 barCapacityWei = vaultRegistry.getBarFineWeightMg(barId) * WEI_PER_MILLIGRAM;
        require(
            mintedAgainstBarWei[barId] + amountWei <= barCapacityWei,
            "IGLD: mint exceeds bar fine gold weight"
        );

        uint256 totalVaultCapacityWei = vaultRegistry.totalVerifiedMilligrams() * WEI_PER_MILLIGRAM;
        require(
            _totalSupply + amountWei <= totalVaultCapacityWei,
            "IGLD: circulating supply exceeds verified vault reserves"
        );

        mintedAgainstBarWei[barId] += amountWei;
        _totalSupply += amountWei;
        _balances[to] += amountWei;

        emit Transfer(address(0), to, amountWei);
        emit GoldMintedAgainstBar(barId, to, amountWei, msg.sender, block.timestamp);
    }

    function burnForPKRRedemption(
        address account,
        uint256 amountWei,
        string calldata voucherNumber
    ) external onlyOperator {
        _burnForRedemption(account, amountWei, voucherNumber);
    }

    function burnForRedemption(
        address account,
        uint256 amountWei,
        string calldata voucherNumber
    ) external onlyOperator {
        _burnForRedemption(account, amountWei, voucherNumber);
    }

    function executeEstateSplit(
        address deceased,
        address[] calldata heirs,
        uint256[] calldata shareBps,
        bytes32 caseHash
    ) external returns (uint256 totalDistributedWei, uint256[] memory amountsWei) {
        require(msg.sender == successionExecutor, "IGLD: caller is not succession executor");
        require(kycRegistry.isFrozen(deceased), "IGLD: deceased wallet must be frozen");

        uint256 estateWei = _balances[deceased];
        amountsWei = new uint256[](heirs.length);

        if (estateWei > 0) {
            _balances[deceased] = 0;
            uint256 distributed = 0;
            for (uint256 i = 0; i < heirs.length; i++) {
                address heir = heirs[i];
                require(heir != address(0), "IGLD: zero heir address");
                require(!kycRegistry.isFrozen(heir), "IGLD: heir account is frozen");

                uint256 shareWei;
                if (i == heirs.length - 1) {
                    shareWei = estateWei - distributed;
                } else {
                    shareWei = (estateWei * shareBps[i]) / TOTAL_BPS;
                    distributed += shareWei;
                }

                amountsWei[i] = shareWei;
                _balances[heir] += shareWei;
                emit Transfer(deceased, heir, shareWei);
            }
        } else {
            for (uint256 i = 0; i < heirs.length; i++) {
                require(heirs[i] != address(0), "IGLD: zero heir address");
                require(!kycRegistry.isFrozen(heirs[i]), "IGLD: heir account is frozen");
            }
        }

        totalDistributedWei = estateWei;
        emit EstateDistributed(caseHash, deceased, estateWei, heirs.length);
    }

    function _transferCompliant(
        address from,
        address to,
        uint256 amountWei
    ) internal {
        require(from != address(0), "IGLD: transfer from zero address");
        require(to != address(0), "IGLD: transfer to zero address");
        require(amountWei > 0, "IGLD: transfer amount must be positive");
        require(!kycRegistry.isFrozen(from), "IGLD: sender account is frozen");
        require(!kycRegistry.isFrozen(to), "IGLD: recipient account is frozen");
        require(kycRegistry.isWhitelisted(from), "IGLD: sender not KYC whitelisted");
        require(kycRegistry.isWhitelisted(to), "IGLD: recipient not KYC whitelisted");

        uint256 senderBalance = _balances[from];
        require(senderBalance >= amountWei, "IGLD: transfer amount exceeds balance");

        unchecked {
            _balances[from] = senderBalance - amountWei;
        }
        _balances[to] += amountWei;

        emit Transfer(from, to, amountWei);
    }

    function _burnForRedemption(
        address account,
        uint256 amountWei,
        string calldata voucherNumber
    ) internal {
        require(account != address(0), "IGLD: burn from zero address");
        require(amountWei > 0, "IGLD: burn amount must be positive");
        require(bytes(voucherNumber).length > 0, "IGLD: empty voucher number");
        require(!kycRegistry.isFrozen(account), "IGLD: account is frozen");

        bytes32 voucherHash = keccak256(bytes(voucherNumber));
        require(!redeemedVouchers[voucherHash], "IGLD: voucher already redeemed");

        uint256 accountBalance = _balances[account];
        require(accountBalance >= amountWei, "IGLD: burn amount exceeds account balance");

        redeemedVouchers[voucherHash] = true;
        unchecked {
            _balances[account] = accountBalance - amountWei;
            _totalSupply -= amountWei;
        }
        totalBurnedWei += amountWei;

        emit Transfer(account, address(0), amountWei);
        emit GoldBurnedForRedemption(account, amountWei, voucherNumber, msg.sender, block.timestamp);
    }
}
