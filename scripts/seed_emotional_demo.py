"""Publish explicitly labelled fictional student posts through the live API."""
import secrets
import time
import requests

BASE = 'http://127.0.0.1:8080/api'
POSTS = [
    ('晨光', '刚刚忍不住给家里打了电话', '拿到比赛一等奖的那一刻我整个人都在发抖。练习了这么久，之前无数次想放弃，今天终于站在台上了！妈妈听到消息也哭了，我真的超级开心，特别骄傲！', False),
    ('雨声', '这次真的让我很受打击', '面试结束回到宿舍，我坐在椅子上哭了半个小时。明明准备了那么久，还是被否定。我特别难过，觉得自己的努力全被辜负了，现在很失落，也不知道下一步怎么调整。', True),
    ('青禾', '冬天也有温柔的瞬间', '早上出门很冷，室友把刚买的热豆浆塞给我。最近事情很多，忽然被人惦记的感觉真的太幸福了。我好感动，也想把这份温暖传给别人。', False),
    ('山岚', '凭什么每次都是我收拾烂摊子', '小组成员答应的东西一拖再拖，昨天还直接消失，最后让我一个人熬夜补完。我真的非常生气，又委屈又疲惫，明明是大家的作业，为什么压力全在我身上？', True),
    ('晨光', '录取通知终于来了', '盯着邮箱刷新了一整晚，收到心仪的实习录用通知时直接从椅子上跳了起来！我太开心了，真的非常激动，想起这几个月的练习和坚持，感觉所有努力都值得。', False),
    ('雨声', '宿舍门关上以后', '和关系最好的朋友发生争执，她说以后不要再找她。回忆里明明有那么多开心的事，现在却连一句话都说不上。我心里特别难受，眼泪停不下来，希望有人能听我说几句。', True),
    ('青禾', '周六图书馆计划', '周六上午准备去图书馆看两章专业课教材，下午去食堂吃饭。如果有人刚好也在那里，可以一起找座位。', False),
    ('山岚', '终于敢在大家面前讲话了', '以前上台讲话就紧张到手心出汗，今天完整讲完了自己的项目。同学向我鼓掌的时候，我快乐得想笑，心里有种特别踏实又自豪的感觉。原来我也能做到！', False),
    ('晨光', '临近考试脑子一团乱', '还有两门考试，复习的时候发现好多知识点都忘了。想到成绩就非常焦虑，晚上也睡不踏实，越着急越看不进去。能不能分享一下你们缓解考前紧张的方法？', True),
    ('雨声', '原来我不是一个人', '今天有人陪我在操场走了很久，没有催我振作，只是安静地听我讲。回来的路上觉得很轻松，特别感激朋友愿意理解我，心里暖暖的。', False),
    ('青禾', '被误会的感觉真糟糕', '因为一件根本不是我做的事被同学指责，解释好几次还是没人愿意听。我真的好委屈，越想越气，回宿舍以后一直掉眼泪。很希望有人能站在我的角度想一想。', True),
    ('山岚', '晚霞把我治愈了', '期末忙完后和朋友骑车去看晚霞，天空变成了粉橘色，我们一路笑着拍照。好久没有这么自在开心了，感觉今天是特别美好的一天，幸福感满满。', False),
]


def main():
    sessions = {}
    for author in dict.fromkeys(p[0] for p in POSTS):
        account = '演示的' + author
        password = secrets.token_urlsafe(24)
        r = requests.post(BASE + '/auth/register', json={'nickname': account, 'password': password}, timeout=15)
        if r.status_code != 201:
            print(f'Skip existing/unavailable demo account: {account} ({r.status_code})', flush=True)
            continue
        r = requests.post(BASE + '/auth/login', json={'account': account, 'password': password, 'role': 'student'}, timeout=15)
        r.raise_for_status()
        sessions[author] = {'Authorization': 'Bearer ' + r.json()['data']['token']}
    success = 0
    for author, title, content, seeking in POSTS:
        if author not in sessions:
            continue
        try:
            r = requests.post(BASE + '/post', headers=sessions[author], json={'title': title, 'content': content,
                'tags': '#模拟演示', 'seeking_support': seeking}, timeout=110)
            d = r.json().get('data') or {}
            if r.status_code == 201:
                print(f"{d['post_id']} {title} | {d.get('sentiment')} {d.get('emotion_value')} | {d.get('category')}", flush=True)
                success += 1
            else:
                print(f'Failed ({r.status_code}): {title}', flush=True)
        except requests.RequestException as exc:
            print(f'Publish uncertain: {title} ({type(exc).__name__}); not retrying automatically', flush=True)
        time.sleep(1.5)
    print(f'Published {success}/{len(POSTS)} demo posts', flush=True)


if __name__ == '__main__':
    main()
