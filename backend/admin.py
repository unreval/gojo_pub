"""管理员命令。明文密码和邀请码只在这里打印一次。

    python backend/admin.py create-admin --username X [--user-id ID]
    python backend/admin.py invite --uses N --days D --note 文本
    python backend/admin.py reset-password --username X
    python backend/admin.py disable --username X
    python backend/admin.py enable --username X
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import auth


def _ready():
    auth.init_auth_tables()


def cmd_create_admin(args):
    _ready()
    password = auth.create_admin(args.username, args.user_id)
    print(f'管理员 {args.username.strip().lower()} 已创建')
    print(f'密码（只显示这一次）：{password}')


def cmd_invite(args):
    _ready()
    code = auth.create_invite(args.uses, args.days, args.note or '')
    print(f'邀请码（只显示这一次）：{code}')


def cmd_reset(args):
    _ready()
    password = auth.reset_password(args.username)
    print(f'已重置 {args.username.strip().lower()} 的密码，并吊销全部令牌')
    print(f'新密码（只显示这一次）：{password}')


def cmd_disable(args):
    _ready()
    auth.set_disabled(args.username, True)
    print(f'已禁用 {args.username.strip().lower()}，并吊销全部令牌')


def cmd_enable(args):
    _ready()
    auth.set_disabled(args.username, False)
    print(f'已重新启用 {args.username.strip().lower()}。旧令牌不会恢复')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='admin.py')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('create-admin')
    p.add_argument('--username', required=True)
    p.add_argument('--user-id', default=None)
    p.set_defaults(func=cmd_create_admin)

    p = sub.add_parser('invite')
    p.add_argument('--uses', type=int, required=True)
    p.add_argument('--days', type=int, required=True)
    p.add_argument('--note', default='')
    p.set_defaults(func=cmd_invite)

    p = sub.add_parser('reset-password')
    p.add_argument('--username', required=True)
    p.set_defaults(func=cmd_reset)

    p = sub.add_parser('disable')
    p.add_argument('--username', required=True)
    p.set_defaults(func=cmd_disable)

    p = sub.add_parser('enable')
    p.add_argument('--username', required=True)
    p.set_defaults(func=cmd_enable)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except auth.AuthError as exc:
        print(exc.message, file=sys.stderr)
        return exc.status if exc.status < 256 else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
