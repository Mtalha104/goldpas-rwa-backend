"""Minimal ABI definitions for GoldPAS RWA smart contracts."""

KYC_COMPLIANCE_REGISTRY_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "account", "type": "address"},
            {"internalType": "bytes32", "name": "kycHash", "type": "bytes32"},
        ],
        "name": "whitelistAccount",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "account", "type": "address"},
            {"internalType": "bool", "name": "frozen", "type": "bool"},
        ],
        "name": "setAccountFrozen",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "isWhitelisted",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "view",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "isFrozen",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "view",
        "type": "function",
    },
]

GOLD_VAULT_REGISTRY_ABI = [
    {
        "inputs": [
            {"internalType": "string", "name": "serialNumber", "type": "string"},
            {"internalType": "uint256", "name": "fineWeightMilligrams", "type": "uint256"},
            {"internalType": "bytes32", "name": "assayHash", "type": "bytes32"},
        ],
        "name": "registerVerifiedBar",
        "outputs": [{"internalType": "bytes32", "name": "", "type": "bytes32"}],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "totalVerifiedMilligrams",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    },
]

INSTITUTIONAL_GOLD_TOKEN_ABI = [
    {
        "inputs": [
            {"internalType": "bytes32", "name": "barId", "type": "bytes32"},
            {"internalType": "address", "name": "to", "type": "address"},
            {"internalType": "uint256", "name": "amountWei", "type": "uint256"},
        ],
        "name": "mintAgainstBar",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "account", "type": "address"},
            {"internalType": "uint256", "name": "amountWei", "type": "uint256"},
            {"internalType": "string", "name": "voucherNumber", "type": "string"},
        ],
        "name": "burnForPKRRedemption",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "from", "type": "address"},
            {"internalType": "address", "name": "to", "type": "address"},
            {"internalType": "uint256", "name": "amountWei", "type": "uint256"},
        ],
        "name": "transferFrom",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "totalSupply",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    },
]

SHARIAH_SUCCESSION_EXECUTOR_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "deceased", "type": "address"},
            {"internalType": "address[]", "name": "heirs", "type": "address[]"},
            {"internalType": "uint256[]", "name": "shareBps", "type": "uint256[]"},
            {"internalType": "bytes32", "name": "caseHash", "type": "bytes32"},
        ],
        "name": "executeSuccession",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]
