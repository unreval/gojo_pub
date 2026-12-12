"""日程任务路由"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth
from tasks import list_tasks, create_task, update_task, delete_task

router = APIRouter()


def _missing():
    return JSONResponse({'error': 'not found'}, status_code=404)


@router.get('/tasks')
def get_tasks(user: auth.User = Depends(auth.current_user), user_id: str = ''):
    return JSONResponse({'tasks': list_tasks(user.id)})


@router.post('/tasks')
def post_task(data: dict, user: auth.User = Depends(auth.current_user)):
    title = (data.get('title') or '').strip()
    if not title:
        return JSONResponse({'error': 'no title'}, status_code=400)
    new_id = create_task(
        user_id=user.id,
        title=title,
        category=data.get('category', '个人'),
        due_date=data.get('due_date'),
        due_time=data.get('due_time'),
        reminder_minutes=data.get('reminder_minutes'),
        repeat_type=data.get('repeat_type', 'none'),
    )
    return JSONResponse({'ok': True, 'id': new_id})


@router.put('/tasks/{task_id}')
def put_task(task_id: int, data: dict, user: auth.User = Depends(auth.current_user)):
    result = update_task(task_id, user.id, data)
    if result is None:
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    if not result:
        return _missing()
    return JSONResponse({'ok': True})


@router.delete('/tasks/{task_id}')
def del_task(task_id: int, user: auth.User = Depends(auth.current_user)):
    if not delete_task(task_id, user.id):
        return _missing()
    return JSONResponse({'ok': True})
