# TailGuard Quant — Solana Long-Tail Liquidity Risk, Slippage-Aware Backtester & LP Planner

> Built from scratch for the **CoinGecko × Superteam "Long Tail" Hackathon** (**Track: Trading & Financial Markets**).  
> 🎥 **2-Minute Walkthrough Video**: **[https://youtu.be/fKbT5V7WxhA](https://youtu.be/fKbT5V7WxhA)**  
> 📊 Market, pool reserve, and historical OHLCV candlestick data powered by **[CoinGecko API](https://www.coingecko.com/en/api)**.

---

## Why TailGuard Quant Exists (The Long-Tail Illusion)

Every week on Solana, traders, liquidity providers (LPs), and DAO treasuries lose capital on **long-tail SPL tokens, newly launched AMM pools, and tokenized RWAs** because standard analytics tools treat thin pools like deep CEX orderbooks:

1. **Illusory Backtest Returns**: Mid-price backtests assume `0.10%` flat slippage. On a `$80,000` Solana Raydium/PumpSwap pool, a `$5,000` trade incurs **nonlinear constant-product (`x * y = k`) price impact** that turns a `+40%` paper strategy into a net loser.
2. **Portfolio Marking Mirages**: Wallet UIs value `$5,300` of a long-tail SPL bag at spot price even when the underlying DEX pool only holds `$10,000` in total reserve (`>50%` instant exit haircut).
3. **Unpriced LP Tail Risk**: High headline `Fee APR` lures LPs into `200%+` annualized volatility pools without quantifying **95% Value-at-Risk (VaR)**, **Expected Shortfall (CVaR)**, or **Impermanent Loss breakeven corridors**.

**TailGuard Quant** solves all three problems end-to-end in a fast, zero-mock-data quantitative terminal.

---

## Product Screenshots

### 1. Unified Quant Risk & Slippage-Aware Backtest Terminal
![TailGuard Quant Main Dashboard](docs/screenshots/01_quant_dashboard.png)

### 2. Multi-Strategy & 2D Vectorized Order Capacity Sweep (`$100 → $100,000`)
![Strategy Switching & Capacity Decay](docs/screenshots/02_strategy_capacity_sweep.png)

### 3. Live Solana Portfolio Exit-Liquidity Stress Scanner
![Solana Wallet Exit Stress Scanner](docs/screenshots/03_wallet_stress_scanner.png)

---

## How CoinGecko API Is Used

TailGuard Quant is driven entirely by live **CoinGecko Onchain DEX & Market API** data (`backend/app/clients/coingecko.py`):

- **Trending & Long-Tail Pool Discovery** (`/onchain/networks/solana/trending_pools` & `/onchain/search/pools?network=solana`): Discovers newly active Solana memecoins, ecosystem tokens, and tokenized RWA/commodity pools (`PAXG`, etc.) along with real-time `base_token_price_usd`, `reserve_in_usd`, 24h swap volume, and inferred DEX fee tiers.
- **Pool Reserve Depth Calibration** (`/onchain/networks/solana/pools/{pool_address}`): Feeds exact USD reserve depth into our constant-product AMM price impact curve (`dx / (R_quote + dx)`) and TWAP slice optimizer.
- **Multi-Timeframe Historical Candlesticks** (`/onchain/networks/solana/pools/{pool_address}/ohlcv/{timeframe}`): Pulls chronological `hour`, `minute`, and `day` OHLCV series (with automatic `hour → minute` fallback for newly launched `<12h` pools) to drive both our vectorized spot backtester and realized volatility ($\sigma$) estimator.
- **Token-to-Pool Liquidity Routing** (`/onchain/networks/solana/tokens/{mint}/pools`): Locates the deepest active Solana pool for every SPL token inside a user's wallet to compute exact liquidation haircuts.
- **Dual-Tier Key Support + SQLite TTL Caching**: Supports both Demo (`x-cg-demo-api-key` on `api.coingecko.com/api/v3`) and Pro (`x-cg-pro-api-key` on `pro-api.coingecko.com/api/v3`) credentials via `.env`, backed by a local SQLite TTL cache to prevent rate-limit exhaustion.

---

## How Solana Is Used

TailGuard Quant integrates directly with **Solana Mainnet JSON-RPC** (`backend/app/clients/solana_rpc.py`) and the Solana execution stack:

1. **On-Chain SPL Mint & Freeze Authority Verification (`getAccountInfo` `jsonParsed`)**: Directly inspects the SPL Token Mint account on Solana Mainnet to verify decimals, total supply, whether `mintAuthority` is still active (infinite dilution risk), and whether `freezeAuthority` is active (token freeze / honeypot risk).
2. **Whale Concentration Audit (`getTokenLargestAccounts`)**: Computes Top-5 and Top-10 holder supply concentration when queried against an indexing RPC endpoint.
3. **Live Wallet Portfolio Exit-Liquidity Scanner (`getBalance` + `getTokenAccountsByOwner` + Phantom/Solflare Connect)**: Connects via `window.solana` (Phantom/Solflare) or inspects any Base58 Solana wallet address to stress-test every held SPL token against real CoinGecko DEX pool reserves.
4. **Solana Actions / Blink Metadata & Guarded Jupiter Routing (`/api/actions/guarded-swap/{pool_address}`)**: Generates Solana Action metadata and pre-guarded Jupiter Swap deep links (`?slippageBps=...`) parameterized with the optimal per-slice TWAP slippage guard computed by our quant engine.

---

## Quantitative Engineering Highlights

- **52.5× Faster 2D NumPy Broadcast Engine**: Instead of iterating over bars and order sizes in Python loops, `backend/app/quant/backtester.py` broadcasts `(12 order sizes × N bars)` in a single C-level NumPy matrix operation (`1.51 ms` vs `79.13 ms` in `backend/tests/benchmark_vectorization.py`).
- **Zero Look-Ahead Spot Execution**: Signals (`Bollinger Mean Reversion`, `EMA Momentum`, `Donchian Volatility Breakout`) execute long/flat spot transitions shifted strictly by 1 bar—reflecting the real constraint that un-borrowable long-tail SPL tokens cannot be shorted on spot AMMs.
- **2,500-Path Vectorized GBM Monte Carlo LP Simulator**: Computes 95% VaR, 95% CVaR (Expected Shortfall), Beat-HODL probability, and exact Impermanent Loss vs Fee Yield breakeven price corridors.

---

## Quick Start (Clone & Run in 60 Seconds)

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & `npm`

### 1. Configure Environment
```bash
cp .env.example .env
# Optional but recommended: paste your free CoinGecko Demo API Key into .env
# COINGECKO_API_KEY=your_key_here
```

### 2. Install Backend & Run Tests
```bash
cd backend
pip install -r requirements.txt
pytest -v
python tests/benchmark_vectorization.py
```

### 3. Build Frontend & Launch Unified Server
```bash
cd ../frontend
npm install
npm run build

cd ../backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```
Open **`http://127.0.0.1:8090`** in your browser.  
*(On Windows PowerShell, you can also run `./start_terminal.ps1` from the project root.)*

---

## Data Attribution

Market prices, DEX pool reserves, and OHLCV historical data are powered by the **[CoinGecko API](https://www.coingecko.com/en/api)**.
