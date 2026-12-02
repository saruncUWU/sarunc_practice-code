"""
题目：485. 最大连续 1 的个数
链接：https://leetcode.cn/problems/max-consecutive-ones/

描述：
给定一个二进制数组 nums ， 计算其中最大连续 1 的个数。

思路备注：
巧妙利用了乘法：当遇到 0 时，(c + 0) * 0 会使计数 c 直接归零；
遇到 1 时，(c + 1) * 1 会保持累加。
"""
from typing import List

class Solution:
    def findMaxConsecutiveOnes(self, nums: List[int]) -> int:
        c = 0
        t = 0
        for num in nums:
            c = (c + num) * num
            if c > t:
                t = c
        return t