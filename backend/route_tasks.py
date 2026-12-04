"""日程任务路由"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from tasks import list_tasks, create_task, update_task, delete_task
from auth import current_user

router = APIRouter(dependencies=[Depends(current_user)])


@router.get('/tasks')
def get_tasks(user: dict = Depends(current_user)):
    return JSONResponse({'tasks': list_tasks(user['id'])})


@router.post('/tasks')
def post_task(data: dict, user: dict = Depends(current_user)):
    data = data or {}
    title = (data.get('title') or '').strip()
    if not title:
        return JSONResponse({'error': 'no title'}, status_code=400)
    new_id = create_task(
        user_id=user['id'],
        title=title,
        category=data.get('category', '个人'),
        due_date=data.get('due_date'),
        due_time=data.get('due_time'),
        reminder_minutes=data.get('reminder_minutes'),
        repeat_type=data.get('repeat_type', 'none'),
    )
    return JSONResponse({'ok': True, 'id': new_id})


@router.put('/tasks/{task_id}')
def put_task(task_id: int, data: dict, user: dict = Depends(current_user)):
    data = data or {}
    if not any(k in data for k in (
        'title', 'category', 'due_date', 'due_time', 'reminder_minutes', 'completed',
        'repeat_type', 'last_completed_date', 'notification_id',
    )):
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    if not update_task(task_id, data, user['id']):
        return JSONResponse({'error': 'not found'}, status_code=404)
    return JSONResponse({'ok': True})


@router.delete('/tasks/{task_id}')
def del_task(task_id: int, user: dict = Depends(current_user)):
    if not delete_task(task_id, user['id']):
        return JSONResponse({'error': 'not found'}, status_code=404)
    return JSONResponse({'ok': True})
