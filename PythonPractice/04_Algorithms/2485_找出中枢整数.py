# 核心公式推导：1到x的和 = x到n的和
# 推导得：2 * (1到x的和) = n(n+1)/2 + x
# 即：x^2 = n(n+1)/2（这是目前我所做的算法题之中，我做的最完美的一道题）

import math
class Solution:
    def pivotInteger(self, n: int) -> int:
        total = n * (n + 1) // 2
        x = math.isqrt(total)
        if x * x == total:
            return x
        else:
            return -1
