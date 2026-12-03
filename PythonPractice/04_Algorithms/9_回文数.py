"""
题目：9. 回文数
链接：https://leetcode.cn/problems/palindrome-number/

描述：
给你一个整数 x ，如果 x 是一个回文整数，返回 true ；否则，返回 false 。
回文数是指正序（从左向右）和倒序（从右向左）读都是一样的整数。

思路备注：
负数一定不是回文数（负号在正序在最前，倒序会跑到最后），先用 x < 0 直接排除；
把整数转成字符串，再用切片 s[::-1] 得到反转串，与原串比较即可判断是否回文。
"""

class Solution:
    def isPalindrome(self, x: int) -> bool:
        if x < 0:
            return False
        s = str(x)
        return s == s[::-1]
