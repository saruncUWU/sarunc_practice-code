class Student:
    def __init__(self, name: str, id: int, grade: str, score: float, band_role: str = ""):
        """
        id: 学号，int
        grade: 年级/班级，str
        score: 成绩/评分，float
        band_role: 乐队担当，str
        """
        self.name = name
        self.id = id
        self.grade = grade
        self.score = score
        self.band_role = band_role

    def study(self):

        if self.name == "矢倉蓬咲":
            print(f"学号 {self.id} 的 {self.name} 正在宿舍学习... 但她目前自主休学中，且极度怕生（“请不要看我的眼睛！”）。")
        elif self.name == "須賀蕾葉":
            print(f"学号 {self.id} 的 {self.name} 正在学习... 虽然身体动得比脑子快，但此刻正努力集中注意力。")
        elif self.name == "馬橋心玖":
            print(f"学号 {self.id} 的 {self.name} 正在学习... 正在高效地完成功课。")
        elif self.name == "四宮寧月":
            print(f"学号 {self.id} 的 {self.name} 正在学习... 正安静地看书。")
        else:
            print(f"学号 {self.id} 的 {self.name} 正在学习... 虽然有点笨拙，但作为鼓手节奏感很好。")

    def eat(self):
        if self.name == "矢倉蓬咲":
            print(f"学号 {self.id} 的 {self.name} 正在吃饭... 菜单是她最喜欢的湿煎饼。")
        elif self.name == "梅里千櫻梨":
            print(f"学号 {self.id} 的 {self.name} 正在吃饭... 吃饭时总算安静了一会儿。")
        else:
            print(f"学号 {self.id} 的 {self.name} 正在吃饭。")

    def __str__(self):
        role_text = f"【{self.band_role}】" if self.band_role else ""
        return f"{self.name}{role_text}，所属：{self.grade}，当前评分：{self.score}"

    # ================= 新增的方法 =================
    def __eq__(self, other):
        """定义 == 运算符的行为：如果学号相同，则视为同一个人"""
        # 如果比较的对象不是 Student 类，直接返回 NotImplemented 让 Python 去处理
        if not isinstance(other, Student):
            return NotImplemented
        return self.id == other.id

    def __hash__(self):
        """由于重写了 __eq__，必须重写 __hash__，以学号为基准计算哈希值"""
        return hash(self.id)
    # ==============================================


# 创建“一家Dumb Rock!”的成员
students = [
    Student("矢倉蓬咲", 101, "新樱女子大学 大学1年 (信息设计学院)", 60.0, "贝斯手"),
    Student("四宮寧月", 202, "月之森女子學園初中部 2年级", 85.0, "键盘手"),
    Student("梅里千櫻梨", 103, "羽丘女子学园 高中1-A", 75.0, "鼓手"),
    Student("馬橋心玖", 204, "花咲川女子学园 高中2-B", 88.0, "吉他手&主唱"),
    Student("須賀蕾葉", 205, "羽丘女子学园 高中2-A", 80.0, "吉他手&主唱"),
]

# ================= 测试 __eq__ 功能 =================
print("--- 测试 __eq__ (相等性比较) ---")
# 创建一个学号相同，但其他信息不同的临时对象
fake_yomogi = Student("冒牌矢倉", 101, "未知", 0.0, "路人")

print(f"students[0] 是 {students[0].name}")
print(f"fake_yomogi 是 {fake_yomogi.name}")

# 因为学号都是 101，所以用 == 比较会返回 True
if students[0] == fake_yomogi:
    print("判定结果: students[0] == fake_yomogi 为 True (因为学号相同，判定为同一个人)")
else:
    print("判定结果: students[0] != fake_yomogi")

# 验证 set 去重功能（利用了 __hash__ 和 __eq__）
print("\n--- 测试 Set 去重功能 ---")
# 把所有人放进集合，再加上那个冒牌货
all_people = set(students)
all_people.add(fake_yomogi)
print(f"原列表有 5 人，加上冒牌货共 6 个对象。")
print(f"放入 Set 后，人数变成了：{len(all_people)} 人 (说明学号重复的被去重了)")
print("=" * 40)
# ===================================================

# 测试输出（原逻辑保留）
for s in students:
    print(s)          # 自动调用 __str__
    s.study()
    s.eat()
    print("-" * 40)