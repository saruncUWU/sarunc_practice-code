# #阶段一：输出、变量、input、算术运算（1–10）
# 1. 打印 Hello, World!
print("Hallo, World!")
# # 2. 创建变量 name = "小明"，打印 你好，小明
name = "小明"
print("你好", name)
# # 3. 创建 a = 3、b = 5，打印它们的和、差、积、商
a = 3
b = 5
print(a + b)
print(a - b)
print(a * b)
print(a / b)
# # 4. 用 input() 读入名字，打印 你好，XXX
Name = input("写下你的名字:")
print("你好," + Name)
# 5. 读入两个整数，输出它们的和
a = int(input("输入一个整数:"))
b = int(input("again:"))
print(a + b)
# # 6. 读入圆的半径 r，输出面积（π 取 3.14，保留两位小数）
R = float(input("输入半径:"))
area = R * R * 3.14
print(f"{area:.2f}")
# 7. 读入摄氏温度 C，输出华氏温度 F（F = C × 9/5 + 32）
c = float(input("输入摄氏度："))
f = c * 9 / 5 + 32
print(f"{f:.1f}")
# 8. 已知 a = 1, b = 2，交换两个变量的值并打印
a = 1
b = 2
a, b = b, a
print(a)
print(b)
# 9. 计算并打印 123 * 456
print(123 * 456)
# 10. 读入年龄，打印 你今年 X 岁，明年 Y 岁
Age = int(input("Enter Age: "))
print(f"今年:{Age},明年:{Age + 1}")

# 阶段二：数据类型、运算符、类型转换（11–20）
# 11. 读入一个三位数，输出百位、十位、个位数字之和
nu = int(input("输入一个三位数字："))
nu1 = (nu // 100)
nu2 = (nu // 10)

# 12. 读入秒数（如 3661），输出 1小时1分1秒
t = int(input("输入秒数："))
hour = t // 3000
minute = (t % 3000) // 600
second = t % 600
print(f"{hour}小时{minute}分{second}秒")
# 13. 读入一个整数，用 % 判断是奇数还是偶数
num = int(input("输入一个整数："))
if num % 2 == 0:
    print("偶数")
else:
    print("奇数")
# 14. 读入身高(m)和体重(kg)，计算 BMI = 体重 ÷ 身高²，保留两位小数
m = float(input("输入身长(m)："))
kg = float(input("输入体重(kg)："))
BMI = kg / (m * m)
print(BMI)
# 15. 读入三个数，输出它们的平均值
a, b, c = float(input("输入三个数字:")).split
print()
# 16. 读入一个整数，输出它的平方和立方
zs = int(input("输入一个整数："))
print(f"平方为{zs * zs}立方为{zs * zs * zs}")
# 17. 把字符串 "123" 转成整数，乘以 2 后打印
# 示例字符串
str_num = "123"
int_num = int(str_num)
print(int_num * 2)
# 18. 读入商品单价和数量，用 f-string 输出总价（保留两位小数）
#
# 19. 计算 17 ÷ 5 的商和余数（用 // 和 %），并验证「商×5 + 余数 = 17」
print(17 % 5)
print(17 // 5)
# 20. 读入一个浮点数，输出它的整数部分（用 int()）
m = float(input("输入一个小数(m)："))
print(int(m))

# 阶段三：if 条件判断（21–32）
# 21. 读入一个数，判断是正数、负数还是零
s = input("键入一个数字：")
if s > 0:
    print("s是正数")
elif s < 0:
    print("s是负数")
elif s == 0:
    print("s=0")

# 22. 读入一个整数，判断能否被 3 整除
s = int(input("键入一个整数："))
if s % 3 == 0:
    print("s能被3整除")
else:
    print("s不能被3整除")
# 23. 读入成绩（0–100），输出等级：≥90 优秀，≥80 良好，≥60 及格，否则不及格
s = int(input("键入成绩："))
if s >= 90:
    print("优秀")
elif s >= 80:
    print("良好")
elif s >= 60:
    print("及格")
else:
    print("不及格")
# 24. 读入年份，判断是否为闰年（能被4整除且不能被100整除，或能被400整除）
s = int(input("键入一个年份："))
if s % 4 == 0 and s % 100 != 0 or s % 400 == 0:
    print("是闰年")
else:
    print("不是闰年")
# 25. 读入三个数，输出其中最大的一个（不许用 max()）
a, b, c = int(input("输入三个整数:")).split()
if a >= b and a >= c:
    print("最大数为:", a)
elif b >= a and b >= c:
    print("最大数为:", b)
else:
    print("最大数为:", c)
# 26. 读入一个字母，判断是元音(a/e/i/o/u)还是辅音
s = input("键入一个字母：")
if s in "aeiou":
    print("是元音")
else:
    print("是辅音")
# 27. 模拟登录：预设用户名 admin、密码 123456，读入并判断，输出「登录成功」或「用户名或密码错误」
s = input("键入用户名：")
password = input("键入密码：")
if s == "admin" and password == "123456":
    print("登录成功")
else:
    print("用户名或密码错误")
# 28. 读入三条边长，先判断能否构成三角形，若能再判断是等边、等腰还是普通三角形
a, b, c = int(input("输入三个边长:")).split()
if a + b > c and a + c > b and b + c > a:
    print("能构成三角形")
    if a == b and b == c:
        print("等边三角形")
    elif a == b or a == c or b == c:
        print("等腰三角形")
    else:
        print("普通三角形")
else:
    print("不能构成三角形")
# 29. 读入年份和月份，输出该月有多少天（注意闰年 2 月）
s = int(input("键入一个年份："))
m = int(input("键入一个月份："))
if m == 2:
    if s % 4 == 0 and s % 100 != 0 or s % 400 == 0:
        print("2月天数为29天")
    else:
        print("2月天数为28天")
else:
    print(f"{m}月天数为{31}")
# 32. 读入一个字符，判断它是大写字母、小写字母、数字还是其他
s = input("键入一个字符：")
if s.isupper():
    print("是大写字母")
elif s.islower():
    print("是小写字母")
elif s.isdigit():
    print("是数字")
else:
    print("是其他字符")

# 33. 用 for 循环打印 1 到 10
for i in range(1, 11):
    print(i)
# 34. 求 1 到 100 的和
for i in range(1, 101):
    i += i
    print(i)
# 35. 求 1 到 100 中所有偶数的和
for i in range(1, 101):
    if i % 2 == 0:
        i += 1
        print(i)

# 36. 打印九九乘法表（下三角形式）
for i in range(1, 10):
    for j in range(1, i+1):
        print(f"{i}*{j}={i*j}", end="\t")
    print()

# 37. 读入 n，用循环计算 n 的阶乘
n = int(input("键入一个整数："))
factorial = 1
for i in range(1, n+1):
    factorial *= i
print(f"{n}的阶乘为{factorial}")
# 38. 读入 n，打印 1 到 n 中所有能被 3 或 5 整除的数
for i in range(1, n+1):
    if i % 3 == 0 or i % 5 == 0:
        print(i)

# 39. 打印斐波那契数列的前 20 项
for i in range(20):
    print(fibonacci[i])


a, b = 0, 1
for _ in range(20):
    print(a)
    a, b = b, a + b



# 40. 读入一个数，判断它是否为素数
s = int(input("键入一个整数："))
if s <= 1:
    print("不是素数")
else:
    for i in range(2, int(s**0.5)+1):
        if s % i == 0:
            print("不是素数")
            break
    else:
        print("是素数")


s = int(input("键入一个整数："))

if s <= 1:
    print("不是素数")
else:
    is_prime = True

    for i in range(2, s):
        if s % i == 0:
            is_prime = False
            break

    if is_prime:
        print("是素数")
    else:
        print("不是素数")
# 44. 猜数字游戏：随机生成 1–100 的数，循环让用户输入，提示「大了/小了」，直到猜中
import random
s = random.randint(1, 100)
while True:
    guess = int(input("键入你猜的数字："))
    if guess == s:
        print("恭喜你猜对了！")
        break
    elif guess > s:
        print("你猜的数字大了")
    else:
        print("你猜的数字小了")

# 45. 打印一个 5 行的 * 直角三角形
for i in range(5):
    print("*" * (i+1))
# 46. 用辗转相除法求两个数的最大公约数（两个数的最大公约数是较小的数字和两个数字相除的余数的最大公约数）
a,b = int(input("键两个整数:")).split()
# 47. 求两个数的最小公倍数
#
# 48. 打印 1–1000 中所有的水仙花数（各位数字立方和等于它本身）
#

# 阶段五：列表（49–62）
# 49. 创建列表 [1,2,3,4,5]，打印它本身、长度、第一个元素、最后一个元素
#
# 50. 求列表中所有元素的和与平均值
#
# 51. 不用 max()，自己写循环找出列表中的最大值
#
# 52. 读入 5 个数字存入列表，从小到大排序输出（先用 sorted()，再用 .sort()）
#
# 53. 反转一个列表（先用切片 [::-1]，再用 .reverse()）
#
# 54. 统计列表中某个元素出现的次数
#
# 55. 列表去重，并且保持原来的顺序
#
# 56. 把两个列表合并成一个，并排序
#
# 57. 给定一个列表，用切片分别输出前 3 个、后 3 个、每隔一个取一个
#
# 58. 读入 5 个数，倒序打印
#
# 59. 把一个列表中的偶数和奇数分别放进两个新列表
#
# 60. 用列表推导式生成 1–10 的平方列表
#
# 61. 手写冒泡排序给列表排序（不许用 sort）
#
# 62. 手写二分查找：在有序列表中查找某个数，返回下标或「没找到」
#

# 阶段六：字符串（63–72）
# 63. 读入一个字符串，输出它的长度、全大写形式、全小写形式
#
# 64. 统计字符串中字母、数字、空格、其他字符各有多少个
#
# 65. 用切片反转一个字符串
#
# 66. 判断一个字符串是否为回文
#
# 67. 统计一句话里有多少个单词（用 split()）
#
# 68. 把字符串中每个单词的首字母大写（先用 .title()，再自己用循环实现一遍）
#
# 69. 把字符串中的某个字符替换成另一个字符
#
# 70. 把 "2024-01-15" 拆成年、月、日并分别打印
#
# 71. 统计字符串中每个字符出现的次数（用字典）
#
# 72. 用 f-string 打印一个对齐的表格，三列：姓名、年龄、分数
#

# 阶段七：字典与集合（73–82）
# 73. 创建字典 {"name":"小明","age":18}，打印 name 的值，再添加一个新键
#
# 74. 遍历字典，分别打印所有键、所有值、所有键值对
#
# 75. 统计一段文字中每个单词出现的次数（用字典）
#
# 76. 合并两个字典（先用 update()，再用 |）
#
# 77. 把字典按值从大到小排序输出
#
# 78. 学生成绩管理：用字典存 {姓名: 成绩}，实现添加、查询、删除、打印全部
#
# 79. 给定两个集合，求交集、并集、差集
#
# 80. 用集合给一个列表去重
#
# 81. 找出两个列表的共同元素
#
# 82. 简易电话簿：字典存 {姓名: 电话}，支持添加和查询，用循环做菜单
#

# 阶段八：函数（83–90）
# 83. 定义函数 add(a, b)，返回两数之和
#
# 84. 定义函数 greet(name="同学")，带默认参数，打印问候语
#
# 85. 定义一个函数，同时返回一个数的平方和立方
#
# 86. 用递归求 n 的阶乘
#
# 87. 用递归求斐波那契数列第 n 项
#
# 88. 定义函数 is_prime(n)，调用它打印 100 以内的素数
#
# 89. 把第 46 题的最大公约数写成函数，并处理传入 0 的情况
#
# 90. 用 lambda + map/filter 把一个列表中的偶数平方后输出
#

# 阶段九：文件、异常、类、综合（91–100）
# 91. 把 "Hello Python" 写入一个文件，再读出来打印
#
# 92. 用 try/except 处理除数为 0 的除法
#
# 93. 读一个文本文件，统计每个单词出现次数，输出前 5 名
#
# 94. 定义 Student 类，有 name、score 属性和一个打印信息的方法
#
# 95. 定义父类 Animal（有 speak 方法）和子类 Dog、Cat，各自重写 speak
#
# 96. 用 random 写剪刀石头布游戏，循环 3 局并统计胜负
#
# 97. 用列表嵌套表示矩阵，写代码实现矩阵转置
#
# 98. 用递归解汉诺塔，打印每一步移动
#
# 99. 写一个能循环使用的计算器：支持 + - * /，输入 q 退出，用 try/except 处理非法输入
#
# 100. 综合项目：通讯录管理系统，支持增删改查，数据保存到文件，启动时读取
