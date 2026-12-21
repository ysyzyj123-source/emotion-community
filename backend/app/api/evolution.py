"""Authenticated post trajectories and anonymous aggregate comparison."""
from flask import request
from flask_jwt_extended import jwt_required
from .post import post_bp, _ok, _fail
from .. import db
from ..models import EmotionEvent, Post, Teacher, SupportCase, EmotionFeedback, EmotionEvaluation
from ..services.evolution import calculate, direction, rounded, VERSION, MOOD
from ..utils.auth_util import current_identity
from ..utils.time_util import format_beijing


def active_cases(post):
    return SupportCase.query.filter_by(student_id=post.user_id, origin='request', status='active')


def serialize_feedback(row):
    return dict(id=row.id,stage=row.stage,time=format_beijing(row.created),mood=row.mood,
                value=MOOD.get(row.mood),helpful=row.helpful,needs_help=row.needs_help,
                conflict=row.conflict,case_id=row.case_id)


@post_bp.put('/<int:post_id>/evolution/reminders')
@jwt_required()
def reminders(post_id):
    role,uid = current_identity()
    body = request.get_json(silent=True)
    if role!='student' or not isinstance(body,dict) or type(body.get('muted')) is not bool:
        return _fail('无效设置',http=403)
    if not Post.query.filter_by(id=post_id,user_id=uid,status=1).with_for_update().first():
        return _fail('无权操作',http=403)
    EmotionEvent.query.filter_by(post_id=post_id,kind='mute').delete()
    if body['muted']:
        db.session.add(EmotionEvent(post_id=post_id,kind='mute',features={}))
    db.session.commit()
    return _ok({'saved':True})


@post_bp.get('/<int:post_id>/evolution')
@jwt_required()
def trajectory(post_id):
    role, uid = current_identity()
    post = Post.query.filter_by(id=post_id,status=1).first()
    if not post or (role!='teacher' and not (role=='student' and uid==post.user_id)):
        return _fail('无权查看',http=403)
    data = calculate(post)
    rows = EmotionFeedback.query.filter_by(post_id=post_id)
    cases = active_cases(post)
    if role=='teacher':
        rows = rows.filter(EmotionFeedback.case_id.in_(cases.filter_by(teacher_id=uid).with_entities(SupportCase.id)))
    else:
        data['cases'] = [dict(id=c.id,name=t.name) for c,t in cases.join(
            Teacher,Teacher.id==SupportCase.teacher_id).add_entity(Teacher)]
    data['feedback'] = [serialize_feedback(row) for row in rows.order_by(EmotionFeedback.id)]
    assessed = [r for r in data['feedback'] if r['value'] is not None]
    if assessed and assessed[-1]['conflict']:
        data['flags'].append('回访与当时表达方向相反')
        data['evidence'] = rounded(data['evidence']*.5)
    if assessed and assessed[-1]['helpful'] is False and (data['support'] or 0)>.35:
        data['flags'].append('支持较多但本人反馈未获帮助')
    return _ok(data)


@post_bp.put('/<int:post_id>/evolution/share')
@jwt_required()
def share(post_id):
    role,uid = current_identity()
    body = request.get_json(silent=True)
    if role!='student' or not isinstance(body,dict) or type(body.get('feedback_id')) is not int or 'case_id' not in body:
        return _fail('未指定回访或无权限',http=403)
    post = Post.query.filter_by(id=post_id,status=1,user_id=uid).with_for_update().first()
    row = EmotionFeedback.query.filter_by(post_id=post_id,id=body['feedback_id']).first()
    case = body['case_id']
    if not post or not row or (case is not None and (type(case) is not int or not active_cases(post).filter_by(id=case).first())):
        return _fail('无权分享此回访',http=403)
    row.case_id = case
    db.session.commit()
    return _ok({'saved':True})


@post_bp.get('/evolution/shared')
@jwt_required()
def shared():
    role,uid = current_identity()
    if role!='teacher':
        return _fail('仅限接收分享的教师',http=403)
    rows = db.session.query(EmotionFeedback,Post).join(Post,Post.id==EmotionFeedback.post_id).join(
        SupportCase,SupportCase.id==EmotionFeedback.case_id).filter(
        SupportCase.teacher_id==uid,SupportCase.student_id==Post.user_id,SupportCase.origin=='request',
        SupportCase.status=='active',Post.status==1).order_by(EmotionFeedback.id.desc()).limit(100)
    return _ok([dict(post_id=p.id,title=p.title,**serialize_feedback(row)) for row,p in rows])


def metrics(pairs):
    if not pairs:
        return {'n':0}
    labels = [(direction(p),direction(t)) for p,t in pairs]
    f1 = []
    for k in (-1,0,1):
        denom = sum(int(p==k)+int(t==k) for p,t in labels)
        if denom:
            f1.append(2*sum(p==t==k for p,t in labels)/denom)
    negatives = sum(t==-1 for _,t in labels)
    return dict(n=len(pairs),accuracy=rounded(sum(p==t for p,t in labels)/len(labels)),
                macro_f1=rounded(sum(f1)/len(f1)),
                mae=rounded(sum(abs(p-t) for p,t in pairs)/len(pairs)),
                recall=rounded(sum(p==t==-1 for p,t in labels)/negatives) if negatives else None)


@post_bp.get('/evolution/evaluation')
@jwt_required()
def evaluation():
    if current_identity()[0]!='admin':
        return _fail('仅管理员可查看汇总',http=403)
    rows = EmotionEvaluation.query.join(Post,Post.id==EmotionEvaluation.post_id).filter(
        Post.status==1,EmotionEvaluation.version==VERSION,
        Post.tags.is_(None) | (~Post.tags.contains('#模拟演示') & ~Post.tags.contains('#校园故事'))).all()
    common = [r for r in rows if all(r.predictions.get(k) is not None for k in 'ABCDE')]
    return _ok(dict(version=VERSION,total=len(rows),common=len(common),
        groups={k:metrics([(r.predictions[k],r.actual) for r in common]) for k in 'ABCDE'}))
