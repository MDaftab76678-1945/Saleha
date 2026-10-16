// contracts/saleha-token/src/lib.rs
// Token state (TOKEN_INFO, BALANCES, MinterData, TokenInfo) is re-exported from
// cw20_base::state; this crate declares no state module of its own.
pub mod contract;
pub mod error;
pub mod msg;

pub use crate::error::ContractError;
