"""
448. 找到所有数组中消失的数字 (Find All Numbers Disappeared in an Array)
难度：简单

题目描述：
给你一个含 n 个整数的数组 nums ，其中 nums[i] 在区间 [1, n] 内。
请你找出所有在 [1, n] 范围内但没有出现在 nums 中的数字，并以数组的形式返回结果。

示例 1：
输入：nums = [4,3,2,7,8,2,3,1]
输出：[5,6]

示例 2：
输入：nums = [1,1]
输出：[2]
"""

class Solution:
    def findDisappearedNumbers(self, nums):
        num_set = set(nums)
        result = []
        
        for i in range(1, len(nums) + 1):
            if i not in num_set:
                result.append(i)
                
        return result
