"""泊松分布模型 - 核心预测引擎"""
import numpy as np
from scipy.stats import poisson


class PoissonModel:
    def __init__(self, max_goals=10):
        self.max_goals = max_goals

    def calculate_lambda(self, attack_strength, defense_strength, league_avg, is_home=False, home_adv=1.15):
        """
        计算预期进球数 λ
        λ = 攻击力 × 防守力 × 联赛均值 × (主场优势)
        """
        factor = home_adv if is_home else 1.0
        return attack_strength * defense_strength * league_avg * factor

    def predict_score_matrix(self, lambda_home, lambda_away, rho=0.0):
        """生成比分概率矩阵 (max_goals × max_goals)。

        rho：Dixon-Coles (1997) 低分修正系数；ρ<0 抬升 0-0/1-1、压低 1-0/0-1，
        修正后整体重归一；rho=0 退化为独立泊松（与旧行为一致）。
        """
        matrix = np.zeros((self.max_goals, self.max_goals))
        for i in range(self.max_goals):
            for j in range(self.max_goals):
                matrix[i][j] = poisson.pmf(i, lambda_home) * poisson.pmf(j, lambda_away)
        if rho:
            matrix = self._apply_dixon_coles(matrix, lambda_home, lambda_away, rho)
        return matrix

    @staticmethod
    def _apply_dixon_coles(matrix, lambda_home, lambda_away, rho):
        """Dixon-Coles 低分 τ 修正（仅作用于 0-0/0-1/1-0/1-1 四格）：

        τ(0,0)=1−λμρ  τ(0,1)=1+λρ  τ(1,0)=1+μρ  τ(1,1)=1−ρ，其余格 τ=1。
        一阶近似保持主客边缘均值不变（泊松恒等 λ·p0(λ)=p1(λ)）；
        τ 逐格下限 0 防极端 λ 下出现负概率；修正后重归一。
        """
        rho = float(rho)
        lh, la = float(lambda_home), float(lambda_away)
        if abs(rho) < 1e-12 or matrix.shape[0] < 2:
            return matrix
        adj = matrix.copy()
        adj[0, 0] *= max(1.0 - rho * lh * la, 0.0)
        adj[0, 1] *= max(1.0 + rho * lh, 0.0)
        adj[1, 0] *= max(1.0 + rho * la, 0.0)
        adj[1, 1] *= max(1.0 - rho, 0.0)
        total = adj.sum()
        if total > 0:
            adj = adj / total
        return adj

    def predict(self, lambda_home, lambda_away, rho=0.0):
        """完整预测: 胜平负概率 + 比分矩阵 + 最可能比分（rho 为 DC 低分修正）"""
        matrix = self.predict_score_matrix(lambda_home, lambda_away, rho=rho)

        home_win = float(np.tril(matrix, -1).sum())
        draw = float(np.trace(matrix))
        away_win = float(np.triu(matrix, 1).sum())

        # 取概率最高的5个比分
        flat = []
        for i in range(self.max_goals):
            for j in range(self.max_goals):
                if i + j <= 6:  # 只考虑合理比分
                    flat.append((f"{i}-{j}", matrix[i][j]))
        flat.sort(key=lambda x: x[1], reverse=True)
        top_scores = flat[:5]

        return {
            "home_win_prob": home_win,
            "draw_prob": draw,
            "away_win_prob": away_win,
            "score_matrix": matrix[:5, :5].tolist(),
            "main_score": top_scores[0][0],
            "alt_scores": [s[0] for s in top_scores[1:4]],
        }
