"""学习跟踪系统 - 启动阶段二每日 Dashboard。"""
import sys
import os


# GBK 终端下确保 UTF-8 输出不会 crash
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    try:
        from study_trace.dashboard import Dashboard
        form = Dashboard()
        result = form.show()
        if result:
            print(f"\u2705 \u5df2\u8bb0\u5f55\uff1a{result['date']} ({result['type']})")
        else:
            print("\u7528\u6237\u53d6\u6d88")
    except Exception as e:
        import traceback
        msg = f"GUI 异常: {e}\n{traceback.format_exc()}"
        print(msg, file=sys.stderr)
        from study_trace.storage import _log
        _log(msg)
        raise


if __name__ == "__main__":
    main()
