# GoldPAS RWA Smart Contracts & On-Chain Integration Guide

Technical reference for the four Solidity smart contracts in `chain/contracts/` and their end-to-end integration with the FastAPI backend (`backend/`) and Blockchain Explorer (`/api/blockchain/*`).

---

## 1. EVM & Relayer Architecture

### 1.1 Local Hardhat EVM Network & Persistent Transaction Journal
GoldPAS runs against a local Ethereum JSON-RPC network configured in `chain/hardhat.config.js`:

| Parameter | Value | Purpose |
| :--- | :--- | :--- |
| **RPC Endpoint** | `http://127.0.0.1:8545` | HTTP & WebSocket JSON-RPC server |
| **Chain ID** | `31337` (`0x7a69`) | Local Hardhat / Besu development chain ID |
| **Solidity / EVM Target** | `0.8.24` (`paris`, optimizer `200` runs) |Deterministic bytecode compilation |
| **Gas Model** | `initialBaseFeePerGas: 0`, `gasPrice: 0` | Zero-gas institutional consortium execution (`type: 0` legacy txs accepted with `gasPrice = 0`) |
| **Block Mining** | `mining: { auto: true, interval: 0 }`, `blockGasLimit: 30_000_000` | Instant single-tx block finality |
| **State Persistence** | `chain/state/tx-journal.json` (`TASK_NODE_GET_PROVIDER`) | Intercepts every `eth_sendRawTransaction` / `eth_sendTransaction` with its mined `blockTimestamp` and replays them via `evm_setNextBlockTimestamp` before port `8545` opens on restart, preserving identical `tx_hash`, `blockNumber`, `blockTimestamp`, and contract state across restarts |

### 1.2 Relayer Signer & Deterministic Contract Addresses (`chain/deployments.json`)
All state-mutating transactions are signed and broadcast by the institutional relayer account (Hardhat Account `#0`), matching `RELAYER_PRIVATE_KEY` in `backend/.env`:

- **Relayer Address:** `0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266`
- **Deployment Script:** `chain/scripts/deploy-and-seed.js` deploys the four contracts in strict nonce order `0..3` from a fresh Account `#0` so EIP-161 `CREATE` addresses (`keccak256(rlp([deployer, nonce]))`) match `backend/.env` deterministically:

| Nonce | Contract Name | Source File | Deterministic Address (`backend/.env`) | Env Variable |
| :---: | :--- | :--- | :--- | :--- |
| `0` | `KYCComplianceRegistry` | `chain/contracts/KYCComplianceRegistry.sol` | `0x5FbDB2315678afecb367f032d93F642f64180aa3` | `KYC_COMPLIANCE_REGISTRY_ADDRESS` |
| `1` | `GoldVaultRegistry` | `chain/contracts/GoldVaultRegistry.sol` | `0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512` | `GOLD_VAULT_REGISTRY_ADDRESS` |
| `2` | `InstitutionalGoldToken` | `chain/contracts/InstitutionalGoldToken.sol` | `0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0` | `INSTITUTIONAL_GOLD_TOKEN_ADDRESS` |
| `3` | `ShariahSuccessionExecutor` | `chain/contracts/ShariahSuccessionExecutor.sol` | `0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9` | `SHARIAH_SUCCESSION_EXECUTOR_ADDRESS` |

Immediately after deployment:
- **Nonce `4`:** `InstitutionalGoldToken.setSuccessionExecutor(0xCf7Ed3AccA5a467e9e704C703E8D87F634fB0Fc9)` authorizes `ShariahSuccessionExecutor` to split frozen deceased estates.
- **Nonces `5..10`:** Whitelists all 6 seeded RBAC/Investor wallets from `backend/seeds/seed_roles_and_users.py` (`maker`, `checker`, `treasury`, `shariah`, `investor1`, `investor2`).
- **Nonce `11`:** Registers physical bar `ARY-KHI-2026-0001` (`999,900` mg = `999.9000` g) from `backend/seeds/seed_demo_gold_bars.py`.

### 1.3 Transaction Signing & Broadcast (`backend/db/web3_client.py`)
`Web3Client` (`web3_client` singleton) manages the `Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 5})` connection and local relayer key (`Account.from_key(settings.RELAYER_PRIVATE_KEY)`).

When `web3_client.send_contract_tx(tx_func, value=0)` is invoked:
1. Queries the relayer's pending nonce via `w3.eth.get_transaction_count(relayer.address, "pending")`.
2. Constructs legacy transaction parameters (`from: relayer.address`, `nonce`, `chainId: 31337`, `gasPrice: 0`, `value`).
3. Calls `tx_func.estimate_gas(...)` and sets `tx_params["gas"] = max(100_000, int(estimated * 1.25))` (falling back to `600_000` gas if estimation fails).
4. Builds calldata via `tx_func.build_transaction(tx_params)`, signs locally with `w3.eth.account.sign_transaction(...)`, and broadcasts raw RLP bytes via `w3.eth.send_raw_transaction(...)`.
5. Blocks on `w3.eth.wait_for_transaction_receipt(tx_hash_bytes, timeout=30)`, raises `RuntimeError` if `receipt["status"] != 1`, and returns `0x`-prefixed transaction hash hex.

### 1.4 Contract Gateway Facade (`backend/src/platform/chain_gateway/`)
- `abis.py` defines minimal JSON ABIs (`KYC_COMPLIANCE_REGISTRY_ABI`, `GOLD_VAULT_REGISTRY_ABI`, `INSTITUTIONAL_GOLD_TOKEN_ABI`, `SHARIAH_SUCCESSION_EXECUTOR_ABI`).
- `gateway.py` (`ChainGateway` / `chain_gateway`) bridges Python domain types (`Decimal` grams, hex strings, wallet addresses) to Solidity types:
  - `_to_bytes32(hex_or_text)`: decodes a 64-character hex string directly into 32 bytes, or computes `hashlib.sha256(text.encode("utf-8")).digest()` when given raw text (such as a bar serial number).
  - `_use_mock()`: returns `False` whenever `web3_client.is_connected()` is `True`. In production/live mode (`CHAIN_MOCK_FALLBACK=false` in `backend/.env`), an unreachable EVM node raises `BlockchainGatewayError` rather than generating simulated hashes.

---

## 2. Contract-by-Contract Specification

### 2.1 `KYCComplianceRegistry.sol`
On-chain identity whitelist and AML / Shariah estate freeze registry.

#### State Variables
- `address public owner` — Contract deployer (`0xf39Fd6...`).
- `mapping(address => bool) public authorizedOperators` — Addresses permitted to whitelist or freeze wallets (relayer enabled at deploy).
- `mapping(address => bool) private _whitelisted` — KYC approval state (relayer pre-whitelisted at genesis).
- `mapping(address => bool) private _frozen` — Account freeze flag (used for compliance holds and deceased Faraid estate locks).
- `mapping(address => bytes32) public kycDocumentHashes` — SHA-256 hash of CNIC/IBAN/KYC dossier per account.
- `mapping(address => uint256) public whitelistedAt` — Block timestamp of latest KYC approval.
- `uint256 public totalWhitelistedAccounts` — Distinct whitelisted wallet count.

#### Functions
| Signature | Access | Description |
| :--- | :--- | :--- |
| `setOperator(address operator, bool authorized)` | `onlyOwner` | Grants or revokes operator privilege. |
| `whitelistAccount(address account, bytes32 kycHash)` | `onlyOperator` | Marks `account` whitelisted, records `kycHash` and `block.timestamp`. Idempotent: re-whitelisting an approved wallet refreshes `kycDocumentHashes[account]` without double-counting `totalWhitelistedAccounts`. |
| `setAccountFrozen(address account, bool frozen)` | `onlyOperator` | Freezes (`true`) or unfreezes (`false`) `account`. |
| `isWhitelisted(address account) view returns (bool)` | `view` | Returns `_whitelisted[account]`. |
| `isFrozen(address account) view returns (bool)` | `view` | Returns `_frozen[account]`. |
| `isCompliant(address account) view returns (bool)` | `view` | Returns `_whitelisted[account] && !_frozen[account]`. |

#### Events
- `OperatorUpdated(address indexed operator, bool authorized)`
- `AccountWhitelisted(address indexed account, bytes32 indexed kycHash, address indexed operator, uint256 timestamp)`
- `AccountFrozenStateChanged(address indexed account, bool frozen, address indexed operator, uint256 timestamp)`

---

### 2.2 `GoldVaultRegistry.sol`
Physical bullion Proof-of-Reserve ledger anchoring Maker-Checker verified gold bars in integer milligrams.

#### Precision & Serial Hashing
- **Weight Scaling:** `1 gram = 1,000 milligrams` (`fineWeightMilligrams = fine_weight_grams * 1000`, so `999.9000 g` -> `999900`). Supports 4-decimal gram precision (`0.001 g = 1 mg`) without floating-point rounding.
- **Deterministic Bar ID:** `computeBarId(serialNumber)` executes EVM precompile `0x02` (`sha256(bytes(serialNumber))`), matching Python `hashlib.sha256(serial_number.encode("utf-8")).hexdigest()` bit-for-bit.

#### Storage
- `struct GoldBarRecord { bytes32 barId; string serialNumber; uint256 fineWeightMilligrams; bytes32 assayHash; address verifiedBy; uint256 verifiedAt; bool exists; }`
- `uint256 public totalVerifiedMilligrams` — Aggregate verified fine gold across all bars in milligrams.
- `uint256 public totalVerifiedBars` — Count of distinct verified bars.
- `mapping(bytes32 => GoldBarRecord) private _bars` & `bytes32[] private _barIds`.

#### Functions
| Signature | Access | Description |
| :--- | :--- | :--- |
| `setOperator(address operator, bool authorized)` | `onlyOwner` | Grants or revokes custody operator role. |
| `computeBarId(string serialNumber) pure returns (bytes32)` | `pure` | Returns `sha256(bytes(serialNumber))`. |
| `registerVerifiedBar(string serialNumber, uint256 fineWeightMilligrams, bytes32 assayHash) returns (bytes32)` | `onlyOperator` | Anchors a verified bar and increments `totalVerifiedMilligrams`. Idempotent if re-called with the identical `serialNumber` and `fineWeightMilligrams` (updates `assayHash`/`verifiedAt` without double-counting reserves); reverts if `fineWeightMilligrams` conflicts with an existing bar. |
| `totalVerifiedMilligrams() view returns (uint256)` | `view` | ABI selector consumed by `abis.py` and `InstitutionalGoldToken`. |
| `totalVerifiedFineGoldMg() view returns (uint256)` | `view` | Convenience alias returning `totalVerifiedMilligrams`. |
| `isBarVerified(bytes32 barId) view returns (bool)` | `view` | True if `barId` exists in vault custody. |
| `getBarFineWeightMg(bytes32 barId) view returns (uint256)` | `view` | Returns `fineWeightMilligrams` for `barId`. |
| `getBar(bytes32 barId) view returns (GoldBarRecord)` | `view` | Returns full `GoldBarRecord` struct (reverts if unknown). |
| `getBarCount() / getBarIdAt(uint256 index)` | `view` | Enumerates registered `barId`s. |

#### Events
- `OperatorUpdated(address indexed operator, bool authorized)`
- `GoldBarVerified(bytes32 indexed barId, string serialNumber, uint256 fineWeightMilligrams, bytes32 indexed assayHash, address indexed verifiedBy, uint256 timestamp)`

---

### 2.3 `InstitutionalGoldToken.sol` (`IGLD`)
1:1 physical gold-backed ERC-20 token enforcing KYC compliance, freeze guards, per-bar Proof-of-Reserve parity, custodial relayer transfers, PKR settlement burns, and Shariah succession hooks.

#### Unit Scaling Constants
- `name = "Institutional Gold Token"`, `symbol = "IGLD"`, `decimals = 18`
- `1.0000 g fine gold = 1 IGLD = 10^18 wei` (`WEI_PER_GRAM = 1_000_000_000_000_000_000`)
- `1 mg fine gold = 0.0010 g = 10^15 wei` (`WEI_PER_MILLIGRAM = 1e15`)
- `TOTAL_BPS = 10000` (`100.00%`)

#### Key State Variables
- `IKYCComplianceRegistry public immutable kycRegistry`
- `IGoldVaultRegistry public immutable vaultRegistry`
- `address public successionExecutor`
- `mapping(bytes32 => uint256) public mintedAgainstBarWei` — Cumulative wei minted per physical `barId`.
- `mapping(bytes32 => bool) public redeemedVouchers` — Replay-protection map keyed by `keccak256(bytes(voucherNumber))`.
- `uint256 public totalBurnedWei` — Cumulative wei burned across all PKR redemptions.

#### Functions
| Signature | Access | Invariants Enforced |
| :--- | :--- | :--- |
| `mintAgainstBar(bytes32 barId, address to, uint256 amountWei)` | `onlyOperator` | Requires `to` whitelisted & unfrozen, `vaultRegistry.isBarVerified(barId)`, `mintedAgainstBarWei[barId] + amountWei <= getBarFineWeightMg(barId) * 1e15` (per-bar parity), and `_totalSupply + amountWei <= totalVerifiedMilligrams() * 1e15` (global vault reserve parity). |
| `transfer(address to, uint256 amountWei) returns (bool)` | Public | Requires both `msg.sender` and `to` to be KYC-whitelisted and unfrozen, and `_balances[msg.sender] >= amountWei`. |
| `transferFrom(address from, address to, uint256 amountWei) returns (bool)` | Public / Operator | Enforces KYC whitelist and non-frozen checks on both `from` and `to`. If `msg.sender` is an `authorizedOperator` (Relayer) or `owner`, executes custodial settlement without requiring prior `approve`; otherwise checks and decrements `_allowances[from][msg.sender]`. |
| `burnForPKRRedemption(address account, uint256 amountWei, string voucherNumber)` | `onlyOperator` | Primary ABI method in `abis.py`. Requires `account` unfrozen, non-empty unused `voucherNumber`, and `_balances[account] >= amountWei`. Marks voucher redeemed, decrements `_balances[account]` and `_totalSupply`, and increments `totalBurnedWei`. |
| `burnForRedemption(address account, uint256 amountWei, string voucherNumber)` | `onlyOperator` | Alias invoking `_burnForRedemption(...)`. |
| `executeEstateSplit(address deceased, address[] heirs, uint256[] shareBps, bytes32 caseHash) returns (uint256, uint256[])` | `msg.sender == successionExecutor` | Requires `kycRegistry.isFrozen(deceased)` and all `heirs[i]` non-zero & unfrozen. Sweeps `_balances[deceased]` to `0` and distributes `shareWei = (estateWei * shareBps[i]) / 10000`, assigning `estateWei - distributed` to the final heir so zero wei dust is ever lost. |
| `totalSupply() / balanceOf(address) / allowance(address,address) / approve(address,uint256)` | Standard ERC-20 | `approve` additionally requires `!kycRegistry.isFrozen(msg.sender)`. |
| `setOperator(address,bool)` / `setSuccessionExecutor(address)` | `onlyOwner` | Administrative role configuration. |

#### Events
- `Transfer(address indexed from, address indexed to, uint256 value)`
- `Approval(address indexed owner, address indexed spender, uint256 value)`
- `GoldMintedAgainstBar(bytes32 indexed barId, address indexed to, uint256 amountWei, address indexed operator, uint256 timestamp)`
- `GoldBurnedForRedemption(address indexed account, uint256 amountWei, string voucherNumber, address indexed operator, uint256 timestamp)`
- `EstateDistributed(bytes32 indexed caseHash, address indexed deceased, uint256 totalDistributedWei, uint256 heirsCount)`

---

### 2.4 `ShariahSuccessionExecutor.sol`
Executes atomic Islamic Faraid inheritance splits (`10,000` basis points) across verified legal heirs once a deceased investor's wallet has been frozen.

#### Storage
- `struct SuccessionRecord { bytes32 caseHash; address deceased; uint256 estateDistributedWei; uint256 heirsCount; address executedBy; uint256 executedAt; bool executed; }`
- `mapping(bytes32 => SuccessionRecord) public successionRecords`
- `uint256 public totalExecutedCases`

#### Functions
| Signature | Access | Invariants Enforced |
| :--- | :--- | :--- |
| `executeSuccession(address deceased, address[] heirs, uint256[] shareBps, bytes32 caseHash)` | `onlyOperator` | Requires `deceased != address(0)`, `heirs.length > 0`, `heirs.length == shareBps.length`, `caseHash != bytes32(0)`, `!successionRecords[caseHash].executed` (replay guard), `kycRegistry.isFrozen(deceased)` (mandatory pre-split estate freeze), `heirs[i] != address(0) && heirs[i] != deceased`, `shareBps[i] > 0`, and `sum(shareBps) == 10000`. Calls `igldToken.executeEstateSplit(...)` and records `SuccessionRecord`. |
| `isCaseExecuted(bytes32 caseHash) view returns (bool)` | `view` | Returns `successionRecords[caseHash].executed`. |
| `setOperator(address operator, bool authorized)` | `onlyOwner` | Grants or revokes Shariah operator role. |

#### Events
- `HeirShareAllocated(bytes32 indexed caseHash, address indexed deceased, address indexed heir, uint256 shareBps, uint256 amountWei)` (emitted per heir)
- `SuccessionExecuted(bytes32 indexed caseHash, address indexed deceased, uint256 totalDistributedWei, address[] heirs, uint256[] shareBps, address indexed executedBy, uint256 timestamp)`

---

## 3. System Call Mapping (API -> Service -> ChainGateway -> Contract -> Explorer)

### Flow 1: KYC Approval (`iam`) & Estate Freeze (`succession`)
1. **KYC Approval:**
   - **HTTP Route:** `POST /api/iam/kyc/{user_id}/review` (`backend/src/platform/iam/routes.py` -> `review_kyc`, role `COMPLIANCE_CHECKER`)
   - **Service:** `IAMService.review_kyc` (`backend/src/platform/iam/service.py`) enforces Maker-Checker (`checker.id != target_user_id`), resolves `doc_hash = target.kyc_doc_hash or sha256(target.email)`, and calls `chain_gateway.whitelist_account(target.wallet_address, doc_hash)`.
   - **ChainGateway -> Solidity:** `KYCComplianceRegistry.whitelistAccount(checksumAddr, _to_bytes32(doc_hash))` -> emits `AccountWhitelisted`.
   - **DB & Audit Persistence:** Stores `tx_hash` in `users.kyc_tx_hash` and `system_logs` (`action="KYC_APPROVED"`, `module="iam"`).
2. **Account Freeze (Deceased Estate Lock):**
   - **HTTP Route:** `POST /api/succession/freeze` (`backend/src/modules/succession/routes/succession_routes.py` -> `initiate_deceased_freeze`, role `SHARIAH_OFFICER`)
   - **Service -> Adapter -> ChainGateway:** `SuccessionService.initiate_freeze` (`backend/src/modules/succession/services/succession_service.py`) -> `SuccessionExecutorContract.freeze_deceased_wallet` -> `chain_gateway.set_account_frozen(deceased.wallet_address, True)`.
   - **Solidity:** `KYCComplianceRegistry.setAccountFrozen(deceased, true)` -> emits `AccountFrozenStateChanged`.
   - **DB & Audit Persistence:** Sets `users.is_frozen = True`, inserts `succession_cases.freeze_tx_hash`, and logs `SUCCESSION_WALLET_FROZEN`.

### Flow 2: Physical Gold Bar Verification (`gold_custody`)
1. **Maker Registration (Off-Chain Stage 1):** `POST /api/custody/bars` (`backend/src/modules/gold_custody/routes/gold_custody_routes.py`, role `VAULT_MAKER`) -> `GoldCustodyService.register_bar` (`backend/src/modules/gold_custody/services/gold_custody_service.py`) validates fineness/weight and creates a `PENDING` `WorkflowTask` (`REGISTER_GOLD_BAR`).
2. **Checker Verification (On-Chain Anchor):**
   - **HTTP Route:** `POST /api/custody/bars/{bar_id}/verify` (role `COMPLIANCE_CHECKER`)
   - **Service -> Adapter:** `GoldCustodyService.verify_bar` approves the Maker-Checker `WorkflowTask`, then calls `GoldVaultRegistryContract.register_verified_bar` (`backend/src/modules/gold_custody/contracts/vault_registry_contract.py`).
   - **ChainGateway Conversion:** `chain_gateway.register_verified_bar(serial_number, fine_weight_grams, assay_doc_hash)` computes:
     - `onchain_bar_id = "0x" + sha256(serial_number.encode("utf-8")).hexdigest()`
     - `fine_milligrams = int((fine_weight_grams * Decimal("1000")).to_integral_value())`
   - **Solidity:** `GoldVaultRegistry.registerVerifiedBar(serialNumber, fine_milligrams, _to_bytes32(assay_doc_hash))` -> emits `GoldBarVerified`.
   - **DB & Audit Persistence:** Saves `gold_bars.onchain_bar_id`, `gold_bars.tx_hash`, `status="VERIFIED"`, and logs `GOLD_BAR_VERIFIED`.

### Flow 3: 1:1 IGLD Token Minting (`tokenization`)
- **HTTP Route:** `POST /api/tokenization/mint` (`backend/src/modules/tokenization/routes/tokenization_routes.py`, role `TREASURY_ADMIN`)
- **Service -> Adapter:** `TokenizationService.mint_against_bar` (`backend/src/modules/tokenization/services/tokenization_service.py`) validates `enforce_supply_parity`, resolves `bar_id_hex = bar.onchain_bar_id or bar.serial_number`, and calls `InstitutionalGoldTokenContract.mint_against_bar` (`backend/src/modules/tokenization/contracts/igld_token_contract.py`).
- **ChainGateway Conversion:** `chain_gateway.mint_against_bar(bar_id_hex, recipient_wallet, grams)` scales `amount_wei = int((grams * Decimal("1000000000000000000")).to_integral_value())`.
- **Solidity:** `InstitutionalGoldToken.mintAgainstBar(_to_bytes32(bar_id_hex), recipient_wallet, amount_wei)` -> emits `Transfer(0x0, to, amountWei)` and `GoldMintedAgainstBar`.
- **DB & Audit Persistence:** Inserts `mint_records` (`tx_hash`, `igld_amount_wei`), updates recipient `portfolio_holdings.igld_balance_grams`, marks `gold_bars.status = "MINTED"` when fully allocated, and logs `IGLD_MINTED`.

### Flow 4: Fractional PKR Purchase & P2P Investor Transfer (`portfolio`)
1. **Fractional Buy (`POST /api/portfolio/buy`, role `INVESTOR`):**
   - `PortfolioService.buy_fractional_gold` (`backend/src/modules/portfolio/services/portfolio_service.py`) converts `pkr_amount / rate_pkr_per_gram` to 4-decimal `grams`, then calls `chain_gateway.transfer_igld(from_wallet=treasury.wallet_address, to_wallet=investor.wallet_address, grams=grams)`.
2. **P2P Transfer (`POST /api/portfolio/transfer`, role `INVESTOR`):**
   - `PortfolioService.p2p_transfer` validates KYC/freeze/balance via `validate_p2p_transfer` and calls `chain_gateway.transfer_igld(from_wallet=sender.wallet_address, to_wallet=receiver.wallet_address, grams=payload.grams)`.
3. **ChainGateway -> Solidity:** `chain_gateway.transfer_igld` scales `amount_wei = int(grams * 10^18)` and invokes `InstitutionalGoldToken.transferFrom(from_wallet, to_wallet, amount_wei)` using the Relayer's custodial operator privilege -> emits `Transfer(from, to, amountWei)`.
4. **DB & Audit Persistence:** Updates `portfolio_holdings`, inserts `portfolio_transactions` (`BUY` or `P2P_TRANSFER`, `tx_hash`), and logs `PORTFOLIO_BUY_IGLD` / `PORTFOLIO_P2P_TRANSFER`.

### Flow 5: PKR Redemption Burn & Bank Payout (`settlement`)
1. **On-Chain Burn (`POST /api/settlement/redeem`, role `INVESTOR`):**
   - **Service -> Adapter:** `SettlementService.request_redemption` (`backend/src/modules/settlement/services/settlement_service.py`) computes PKR gross/fee/net, generates unique `voucher_number`, and calls `SettlementBurnContract.burn_for_pkr_redemption` (`backend/src/modules/settlement/contracts/settlement_burn_contract.py`).
   - **ChainGateway -> Solidity:** `chain_gateway.burn_for_pkr_redemption(wallet_address, grams, voucher_number)` scales `amount_wei = int(grams * 10^18)` and calls `InstitutionalGoldToken.burnForPKRRedemption(account, amount_wei, voucher_number)` -> emits `Transfer(account, 0x0, amountWei)` and `GoldBurnedForRedemption`.
   - **DB & Audit Persistence:** Decrements `portfolio_holdings.igld_balance_grams`, inserts `redemption_requests` (`status="BURNED_ON_CHAIN"`, `burn_tx_hash`), inserts `portfolio_transactions` (`tx_type="REDEEM"`), and logs `REDEMPTION_BURNED`.
2. **Bank Clearing Callback (`POST /api/settlement/redemptions/{redemption_id}/clear`, role `TREASURY_ADMIN`):**
   - `SettlementService.clear_bank_payout` marks `status="CLEARED"`, stores RTGS `clearing_reference`, and logs off-chain settlement completion `REDEMPTION_PKR_CLEARED`.

### Flow 6: Shariah Faraid Estate Distribution (`succession`)
- **HTTP Route:** `POST /api/succession/cases/{case_id}/execute` (`backend/src/modules/succession/routes/succession_routes.py`, role `SHARIAH_OFFICER`)
- **Service -> Calculator -> Adapter:** `SuccessionService.execute_split` (`backend/src/modules/succession/services/succession_service.py`) computes exact basis-point shares summing to `10000` via `calculate_faraid_shares` (`backend/src/modules/succession/rules/faraid_calculator.py`), hashes `case_hash = sha256(f"{case.id}:{case.death_cert_hash}:{case.frc_doc_hash}")`, and calls `SuccessionExecutorContract.execute_succession` (`backend/src/modules/succession/contracts/succession_executor_contract.py`).
- **ChainGateway -> Solidity:** `chain_gateway.execute_succession` calls `ShariahSuccessionExecutor.executeSuccession(deceased, heirs, share_bps, _to_bytes32(case_hash))`, which invokes `InstitutionalGoldToken.executeEstateSplit(...)` -> emits `Transfer` per heir, `EstateDistributed`, `HeirShareAllocated` per heir, and `SuccessionExecuted`.
- **DB & Audit Persistence:** Zeroes deceased `portfolio_holdings`, credits registered heir holdings, saves `succession_heirs` and `succession_cases.execution_tx_hash` (`status="EXECUTED"`), and logs `SUCCESSION_EXECUTED`.

### Receipt Enrichment & 5-Stage Lifecycle (`backend/src/platform/chain_explorer/`)
Mounted in `backend/app.py` at `/api/blockchain` (`routes.py` -> `ChainExplorerService` in `service.py`):
- **`GET /api/blockchain/summary`:** Probes `w3.eth.chain_id` & `w3.eth.block_number`, aggregates confirmed vs off-chain counts, computes exact `minted_igld_grams`, `transferred_igld_grams`, `burned_igld_grams`, `verified_vault_gold_grams`, `settled_pkr_volume`, and builds the chronological `cumulative_series`.
- **`GET /api/blockchain/transactions`** & **`GET /api/blockchain/transactions/{tx_hash}`:**
  - `_collect_db_records` deduplicates hashes across `system_logs` and all 6 domain tables (`users`, `gold_bars`, `mint_records`, `portfolio_transactions`, `redemption_requests`, `succession_cases`) and correlates `workflow_tasks` Maker-Checker timestamps.
  - `_enrich_single_tx` queries live `w3.eth.get_transaction_receipt(tx_hash)`, `w3.eth.get_transaction(tx_hash)`, and `w3.eth.get_block(block_number)` to populate `status` (`CONFIRMED` / `REVERTED` / `UNVERIFIED_OFFLINE`), `gas_used`, `nonce`, `confirmations`, `contract_name`, calldata preview, and raw event log `topics[]`.
  - `_build_lifecycle` synthesizes the causally monotonic 5-stage lifecycle (`INITIATED` -> `COMPLIANCE_CHECK` -> `RELAYER_SIGNED` -> `MINED_ONCHAIN` -> `FINALIZED`).

---

## 4. Local Operations & Verification Commands

All commands below assume Windows PowerShell from the repository root (`FYP - Backend`). Always invoke `npm.cmd` and `npx.cmd`.

### 4.1 Start Persistent Hardhat JSON-RPC Node (`127.0.0.1:8545`)
```powershell
npm.cmd --prefix chain run node
```
*(Automatically replays `chain/state/tx-journal.json` on startup if prior transactions exist, restoring exact block numbers, timestamps, and receipts.)*

### 4.2 Deploy Contracts & Seed Initial Demo State
```powershell
npm.cmd --prefix chain run deploy:local
```
*(Idempotent: deploys nonces `0..3`, wires `ShariahSuccessionExecutor` at nonce `4`, whitelists the 6 demo wallets at nonces `5..10`, registers `ARY-KHI-2026-0001` at nonce `11`, and writes `chain/deployments.json`.)*

### 4.3 Run Solidity Smart Contract Test Suite
```powershell
npm.cmd --prefix chain test
```

### 4.4 Sync Supabase Database Records with Live EVM Chain
Ensure `CHAIN_MOCK_FALLBACK=false` in `backend/.env`, then run:
```powershell
python -m backend.seeds.sync_real_chain
```

### 4.5 Inspect Live Chain State & Receipts via JSON-RPC
```powershell
# Check Chain ID (0x7a69 = 31337) and Latest Block Number
Invoke-RestMethod -Uri "http://127.0.0.1:8545" -Method Post -ContentType "application/json" `
  -Body '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}'

# Verify Deployed Contract Bytecode (e.g. InstitutionalGoldToken)
Invoke-RestMethod -Uri "http://127.0.0.1:8545" -Method Post -ContentType "application/json" `
  -Body '{"jsonrpc":"2.0","method":"eth_getCode","params":["0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0","latest"],"id":2}'

# Fetch Mined Receipt & Emitted Logs for Any Transaction Hash
Invoke-RestMethod -Uri "http://127.0.0.1:8545" -Method Post -ContentType "application/json" `
  -Body '{"jsonrpc":"2.0","method":"eth_getTransactionReceipt","params":["<0x_TX_HASH>"],"id":3}' | ConvertTo-Json -Depth 6
```
