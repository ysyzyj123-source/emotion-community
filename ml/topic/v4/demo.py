"""Interactive local-only topic predictions. No database or external review."""
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'

from ensemble import Predictor, LABELS


def main():
    print('正在校验并加载本地帖子分类模型，请稍候。',flush=True)
    predictor = Predictor()
    print('输入单行帖子，直接按回车退出。不会发帖或保存输入。')
    while True:
        try:
            text = input('\n帖子 > ').strip()
        except (KeyboardInterrupt, EOFError):
            break
        if not text:
            break
        p = predictor.probabilities([text])[0]
        idx = p.argsort()[::-1][:3]
        print('  '.join(f'{LABELS[i]} {p[i]:.1%}' for i in idx))
        if p[idx[0]]<.5 or p[idx[0]]-p[idx[1]]<.08:
            print('候选类别较难区分，建议人工确认。')


if __name__ == '__main__':
    main()
