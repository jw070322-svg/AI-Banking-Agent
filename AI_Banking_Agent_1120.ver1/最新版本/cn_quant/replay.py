"""Replay the last reporting window from a completed CN research run."""
import json
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def market_replay():
    folder = Path(os.environ.get("BANKING_CN_QUANT_RUN") or ROOT / "snapshot")
    return replay(folder)


def replay(folder):
    import numpy as np
    import pandas as pd
    from .src.quant_agent.portfolio.optimizer import PortfolioConfig, target_weights

    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    if (config["market"], config["strategy"]) != ("cn", "cn_factor_v2"):
        raise ValueError("Expected cn_factor_v2 CN research data")
    strategy = config["strategy_config"]
    risk = config["risk_config"]
    policy = strategy["portfolio"]
    portfolio = PortfolioConfig(policy["edge_threshold"], policy["lambda_vol"],
                                policy["max_names"], risk["max_weight_per_name"],
                                risk["max_gross_exposure"])
    fold = json.loads((folder / "folds.json").read_text(encoding="utf-8"))["folds"][-1]
    threshold = float(fold["chosen_threshold"])
    if not 0 <= threshold <= 1:
        raise ValueError("Invalid research threshold")
    frame = pd.read_csv(folder / "oos_predictions.csv", usecols=[
        "date", "symbol", "model", "window", "p_up", "mu_net", "vol"])
    rows = frame[(frame["model"] == strategy["model"]["primary"])
                 & (frame["window"] == "report")
                 & frame["date"].between(fold["report_start"], fold["report_end"])]
    universe = config["market_config"]["universe"]
    if (rows.empty or rows.duplicated(["date", "symbol"]).any()
            or not rows["symbol"].isin(universe).all()
            or not np.isfinite(rows[["p_up", "mu_net", "vol"]]).all().all()
            or not rows["p_up"].between(0, 1).all() or (rows["vol"] <= 0).any()):
        raise ValueError("Invalid CN prediction rows")
    dates = []
    for date, group in rows.groupby("date", sort=True):
        candidates = group[group["p_up"] >= threshold].set_index("symbol")
        weights = target_weights(candidates["mu_net"], candidates["vol"], portfolio).weights
        stocks = [{"symbol": r.symbol, "p_up": r.p_up, "mu_net": r.mu_net,
                   "weight": float(weights.get(r.symbol, 0))}
                  for r in group.sort_values("symbol").itertuples()]
        dates.append({"date": date, "cash": 1 - float(weights.sum()), "stocks": stocks})
    return {"strategy": config["strategy"], "run_id": config["run_id"],
            "universe_size": len(universe), "days": dates}
