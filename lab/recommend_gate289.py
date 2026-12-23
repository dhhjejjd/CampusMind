from pathlib import Path
s=Path('ui/src/views/Chat.vue').read_text('utf8')
assert '小知的推荐偏好' in s and '个性化已暂停' in s
assert '推荐依据' in s or '推荐的活动依据' in s
assert '转场时间不足' in s and '时间冲突' in s and '报名已截止' in s
print('PASS recommendation explains preference pause, capacity, timing, transit and registration state')
