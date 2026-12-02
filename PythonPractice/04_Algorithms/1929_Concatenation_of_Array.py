"""
题目：1929. 数组串联
链接：https://leetcode.cn/problems/concatenation-of-array/

描述：
给你一个长度为 n 的整数数组 nums。请你构建一个长度为 2n 的答案数组 ans，数组下标从 0 开始计数。
对于所有 0 <= i < n 的 i，满足 ans[i] == nums[i] 且 ans[i + n] == nums[i]。
具体而言，ans 由两个 nums 数组串联形成。返回数组 ans。
"""

from typing import List

class Solution:
    def getConcatenation(self, nums: List[int]) -> List[int]:
        return nums + nums