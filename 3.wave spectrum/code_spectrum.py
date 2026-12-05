"""规范设计谱计算及绘图，图片默认保存到本目录的 output/。"""
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# ================== Parameters ==================
SITE_GROUP = "2"        # 1, 2, 3
SITE_CATEGORY = "3"     # I_0, I_1, II, III, IV
ZAT = 0.05              # 阻尼比，5%
SEISMIC_FREQUENCY = "3" # 1, 3
INTENSITY_LEVEL = "8.5" # 6, 7, 7.5, 8, 8.5, 9
X_MAX = 4.0             # 最大周期，秒
Y_MAX = 3.0             # 最大加速度，g
# ================================================

T_GS = {
    "1": {"1": 0.20, "2": 0.25, "3": 0.35, "4": 0.45, "5": 0.65},
    "2": {"1": 0.25, "2": 0.30, "3": 0.40, "4": 0.55, "5": 0.75},
    "3": {"1": 0.30, "2": 0.35, "3": 0.45, "4": 0.65, "5": 0.90},
}

ALPHA_MAXS = {
    "1": {"6": 0.04, "7": 0.08, "7.5": 0.12, "8": 0.16, "8.5": 0.24, "9": 0.32},
    "3": {"6": 0.28, "7": 0.50, "7.5": 0.72, "8": 0.90, "8.5": 1.20, "9": 1.40},
}

T_G = T_GS[SITE_GROUP][SITE_CATEGORY] + 0.05 if SEISMIC_FREQUENCY == "3" else T_GS[SITE_GROUP][SITE_CATEGORY]
ALPHA_MAX = ALPHA_MAXS[SEISMIC_FREQUENCY][INTENSITY_LEVEL]

def damping_adjustment(zeta: float):
    """按图中公式计算阻尼修正系数 γ、η1、η2。"""
    gamma = 0.9 + (0.05 - zeta) / (0.3 + 6.0 * zeta)
    eta1 = 0.02 + (0.05 - zeta) / (4.0 + 32.0 * zeta)
    eta1 = max(eta1, 0.0)
    eta2 = 1.0 + (0.05 - zeta) / (0.08 + 1.6 * zeta)
    eta2 = max(eta2, 0.55)
    return gamma, eta1, eta2


def design_response_spectrum(T, Tg = T_G, zeta=ZAT, alpha_max=ALPHA_MAX):
    """按标准设计反应谱公式计算 α(T)。"""
    T = np.asarray(T, dtype=float)
    gamma, eta1, eta2 = damping_adjustment(zeta)
    alpha = np.zeros_like(T, dtype=float)

    mask1 = (T >= 0.0) & (T <= 0.1)
    alpha[mask1] = ((eta2-0.45)/0.10*T[mask1]+0.45) * alpha_max

    mask2 = (T > 0.1) & (T <= Tg)
    alpha[mask2] = eta2 * alpha_max

    mask3 = (T > Tg) & (T <= 5.0 * Tg)
    alpha[mask3] = ((Tg/T[mask3])**gamma) * eta2 * alpha_max

    mask4 = T > 5.0 * Tg
    alpha[mask4] = (eta2*(0.2**gamma)-eta1*(T[mask4]-5.0*Tg)) * alpha_max

    return alpha


def plot_design_spectrum(output_path=OUTPUT_DIR / "design_spectrum.png"):
    """绘制设计反应谱并保存图片。"""
    T = np.linspace(0.0, 6.0, 2000)
    alpha = design_response_spectrum(T, Tg=T_G, zeta=ZAT, alpha_max=ALPHA_MAX)

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(T, alpha, "k", linewidth=2)
    ax.set_title(f"Design Response Spectrum (Tg = {T_G:.2f}s, ξ = {ZAT:.2f})")
    ax.set_xlabel("Period T (s)")
    ax.set_ylabel("Seismic Influence Coefficient α")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.set_xlim(0, X_MAX)
    ax.set_ylim(0, max(alpha.max() * 1.2, Y_MAX))

    plt.tight_layout()
    output_path = Path(output_path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=300)
    plt.close(fig)
    print(f"已保存图片：{output_path}")


if __name__ == "__main__":
    plot_design_spectrum()
