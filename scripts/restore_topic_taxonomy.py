"""Undo only the experimental taxonomy migration using its verified snapshot.

Never import a SQL dump or replace a table. Only update category columns of
matching historical posts and their unchanged topic result rows.
"""
import argparse
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app import create_app,db
from app.models import Post,Category,TopicResult
from app.services.taxonomy import experimental_route_topic
from config import Config


def tuples(line):
    row=[]; token=[]; quoted=False; was_quoted=False; in_row=False; i=0
    escapes={'0':'\0','n':'\n','r':'\r','t':'\t','b':'\b','Z':'\x1a'}
    while i<len(line):
        c=line[i]; i+=1
        if quoted:
            if c=='\\':
                c=line[i]; i+=1; token.append(escapes.get(c,c))
            elif c=="'":
                if i<len(line) and line[i]=="'": token.append("'"); i+=1
                else: quoted=False
            else: token.append(c)
        elif c=="'": quoted=True; was_quoted=True
        elif c=='(' and not in_row: row=[];token=[];in_row=True;was_quoted=False
        elif in_row and c in ',)':
            value=''.join(token)
            row.append(value.encode('latin1').decode('utf-8') if was_quoted else (None if value=='NULL' else value))
            token=[];was_quoted=False
            if c==')': yield row;in_row=False
        elif in_row: token.append(c)
    if quoted or in_row: raise ValueError('Incomplete SQL tuple')


def snapshot(path):
    data=path.read_bytes()
    expected=path.with_suffix('.sha256').read_text(encoding='ascii').split()[0]
    if hashlib.sha256(data).hexdigest()!=expected: raise ValueError('Snapshot checksum mismatch')
    text=data.decode('latin1')
    result={}
    for table in ('post','category','topic_result'):
        ddl=re.search(r'CREATE TABLE `'+table+r'` \((.*?)\n\)',text,re.S)
        cols=re.findall(r'^  `([^`]+)`',ddl.group(1),re.M)
        rows=[]
        for match in re.finditer(r'^INSERT INTO `'+table+r'` VALUES (.*);\r?$',text,re.M):
            for row in tuples(match.group(1)):
                if len(row)!=len(cols): raise ValueError('Unexpected dump column count')
                rows.append(dict(zip(cols,row)))
        if not rows: raise ValueError('Snapshot contains no rows for '+table)
        result[table]={int(row['id']):row for row in rows}
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);p.add_argument('--apply',action='store_true');args=p.parse_args()
    old=snapshot(args.snapshot)
    Config.AUTO_CREATE_TABLES=False
    with create_app().app_context():
        cats={c.name:c.id for c in Category.query.all()}
        changes=Counter(); skipped=0; topic_changes=0
        for post in Post.query.all():
            before=old['post'].get(post.id)
            if not before: continue
            old_id=int(before['category_id'])
            if post.category_id==old_id: continue
            old_name=old['category'][old_id]['name']
            candidate=experimental_route_topic(before['title']+'\n'+before['content'],old_name,emergency=before['emergency'])
            expected_id=cats.get(candidate)
            if (post.title!=before['title'] or post.content!=before['content'] or candidate==old_name
                    or post.category_id!=expected_id or post.category_label!=candidate):
                skipped+=1; continue
            changes[(candidate,old_name)]+=1
            post.category_id=old_id;post.category_label=before['category_label']
            for row in TopicResult.query.filter_by(post_id=post.id):
                saved=old['topic_result'].get(row.id)
                if saved and int(saved['post_id'])==post.id and row.category_id==expected_id and row.topic_label==candidate:
                    row.category_id=int(saved['category_id']) if saved['category_id'] is not None else None
                    row.topic_label=saved['topic_label'];topic_changes+=1
        if args.apply: db.session.commit()
        else: db.session.rollback()
        print('Mode:', 'applied' if args.apply else 'dry-run','posts:',sum(changes.values()),'topic results:',topic_changes,'skipped:',skipped)
        for (a,b),n in changes.items(): print(a,'->',b,n)


if __name__=='__main__': main()
