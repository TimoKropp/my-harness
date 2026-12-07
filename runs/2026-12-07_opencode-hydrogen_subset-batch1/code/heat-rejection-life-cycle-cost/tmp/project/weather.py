"""
Weather data processing for Papago Federal Center (Phoenix Sky Harbor Airport LCD 2022-2024).
Follows DC-02 Sec 5.1-5.4, UFC 3-410-01 Sec 2-4.2.4, GSA PBS-P100 Sec 5.1.3 & 5.3.1.
"""
import numpy as np
import pandas as pd
import params


def load_weather_summary():
    dfs = [pd.read_csv(f, low_memory=False) for f in params.WEATHER_FILES]
    df = pd.concat(dfs, ignore_index=True)
    obs = df[df["REPORT_TYPE"].isin(params.VALID_REPORT_TYPES)].copy()

    obs["DB_F"] = pd.to_numeric(obs["HourlyDryBulbTemperature"].astype(str).str.rstrip("s"), errors="coerce")
    obs["WB_F"] = pd.to_numeric(obs["HourlyWetBulbTemperature"].astype(str).str.rstrip("s"), errors="coerce")
    obs["P_inHg"] = pd.to_numeric(obs["HourlyStationPressure"].astype(str).str.rstrip("s"), errors="coerce")

    wb_vals = np.sort(obs["WB_F"].dropna().to_numpy())
    db_vals = np.sort(obs["DB_F"].dropna().to_numpy())
    p_vals = obs["P_inHg"].dropna().to_numpy()

    # Percentile: value exceeded p% of observations over POR
    idx_10 = int(np.ceil((1.0 - params.TOWER_WB_EXCEEDANCE_PCT / 100.0) * len(wb_vals))) - 1
    idx_04 = int(np.ceil((1.0 - params.REDUNDANCY_WB_EXCEEDANCE_PCT / 100.0) * len(wb_vals))) - 1
    idx_996 = int(np.floor((1.0 - params.FREEZE_DB_PERCENTILE_PCT / 100.0) * len(db_vals)))

    wb_10_raw = float(wb_vals[idx_10])
    wb_04_raw = float(wb_vals[idx_04])
    db_996 = float(db_vals[idx_996])

    design_wb_F = wb_10_raw + params.TOWER_WB_ADDER_F
    redundancy_wb_F = wb_04_raw + params.TOWER_WB_ADDER_F
    mean_pressure_inHg = float(p_vals.mean())
    mean_pressure_Pa = mean_pressure_inHg * params.INHG_TO_PA

    # Scenario bins (DC-02 Sec 5.3)
    valid = obs.dropna(subset=["DB_F", "WB_F"]).copy()
    valid["WB_bin"] = np.floor(valid["WB_F"] / params.BIN_WB_WIDTH_F) * params.BIN_WB_WIDTH_F + params.BIN_WB_WIDTH_F / 2.0
    valid["DB_bin"] = np.floor(valid["DB_F"] / params.BIN_DB_WIDTH_F) * params.BIN_DB_WIDTH_F + params.BIN_DB_WIDTH_F / 2.0
    valid["DB_bin"] = np.maximum(valid["DB_bin"], valid["WB_bin"])

    bins = (
        valid.groupby(["WB_bin", "DB_bin"], as_index=False)
        .size()
        .rename(columns={"size": "ObsCount", "WB_bin": "WetBulb_F", "DB_bin": "DryBulb_F"})
        .sort_values(["WetBulb_F", "DryBulb_F"])
        .reset_index(drop=True)
    )
    bins["Hours"] = bins["ObsCount"] * (params.ANNUAL_HOURS / bins["ObsCount"].sum())

    return {
        "n_fm15_fm16": len(obs),
        "n_valid_wb": len(wb_vals),
        "n_valid_db": len(db_vals),
        "n_valid_pairs": len(valid),
        "wb_10_raw_F": wb_10_raw,
        "wb_04_raw_F": wb_04_raw,
        "design_wb_F": design_wb_F,
        "redundancy_wb_F": redundancy_wb_F,
        "db_996_F": db_996,
        "mean_pressure_inHg": mean_pressure_inHg,
        "mean_pressure_Pa": mean_pressure_Pa,
        "bins": bins,
    }


if __name__ == "__main__":
    w = load_weather_summary()
    for k, v in w.items():
        if k != "bins":
            print(f"{k}: {v}")
    print("bins shape:", w["bins"].shape, "sum hours:", w["bins"]["Hours"].sum())
