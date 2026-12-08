"""
645. 错误的集合 (Set Mismatch)
难度：简单

题目描述：
集合 s 包含从 1 到 n 的整数。不幸的是，因为数据错误，导致集合里面某一个数字复制成了集合里面的另外一个数字的值，
导致集合丢失了一个数字并且有一个数字重复。
给定一个数组 nums 代表了该集合发生错误后的结果。
请你找出重复出现的整数，再找到丢失的整数，将它们以数组的形式返回。

示例 1：
输入：nums = [1,2,2,4]
输出：[2,3]

示例 2：
输入：nums = [1,1]
输出：[1,2]
"""

class Solution:
    def findErrorNums(self, nums: list[int]) -> list[int]:
        n = len(nums)
        count = [0] * (n + 1)
        
        for x in nums:
            count[x] += 1
            
        dup = missing = -1
        for i in range(1, n + 1):
            if count[i] == 2:
                dup = i
            elif count[i] == 0:
                missing = i
                
        return [dup, missing]
