#!/usr/bin/env python3
"""Private sequential requirements interview; does not run or modify the engine."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import time
from urllib import request, parse, error
try:
    from .send_telegram_report import load_telegram_config
except ImportError:
    from send_telegram_report import load_telegram_config

QUESTIONS = [
 ("Какой результат следующего этапа даст тебе ощущение: «теперь мы сделали нужное»?", ["Сам собираю свой эффект", "Агент создаёт эффект без правок движка", "Готовые красивые примеры + инструменты", "Всё перечисленное"]),
 ("Для кого прежде всего должна быть удобна первая рабочая версия? Остальные пути не удаляем.", ["Новичок без знаний", "Я вместе с агентом", "Художник / разработчик", "Все три уровня сразу"]),
 ("Какой визуал нужен? Можно отметить несколько направлений и пояснить, где какое.", ["Реалистичный огонь, дым, искры", "Объёмная эффектная магия", "Стилизованные эффекты тоже нужны", "Разные стили, не один шаблон"]),
 ("Пришли 1–3 главных референса: видео, картинки, файлы или ссылки. Напиши, ЧТО нравится: форма, движение, объём, переходы. Можно прислать и плохой пример с пояснением.", []),
 ("Что делать с уже перенесёнными эффектами и Niagara-работой? Сейчас полный перенос Niagara отложен.", ["Использовать как строительные блоки", "Сначала сделать их редактируемыми", "Импорт готовых ассетов нужен позже", "Нужно отдельно обсудить границу импорта"]),
 ("Как тебе понятнее собирать эффект? Это про действия, не окончательный дизайн.", ["Слои, внутри список модулей", "Граф эмиттеров, внутри модули", "Простой режим + подробный граф", "Покажите позже оба на одном примере"]),
 ("С чего ты хочешь начинать создание эффекта?", ["Описание агенту", "Картинка / видео-референс", "Нарисовать путь или жест", "Шаблон и понятные настройки", "С пустого эффекта вручную"]),
 ("Что обязательно нужно менять самому уже в первом этапе?", ["Форма, объём, направление", "Движение и скорость", "Рождение, длительность, исчезновение", "Цвет, свечение, плотность", "Материалы, текстуры, слои"]),
 ("Какие возможности особенно нужны для ощущения настоящего 3D? Можно прислать пример.", ["Обход камерой, объём не пропадает", "Следы, ленты, slash по траектории", "Освещение и мягкие пересечения", "Фазы развиваются в одну цельную энергию", "Хочу обсудить на референсе"]),
 ("Как хочешь работать с материалами и ресурсами?", ["Хорошая готовая библиотека", "Свои текстуры, маски, mesh", "Материал из переиспользуемых функций", "Точные настройки / отдельный граф", "Все пути без разных форматов данных"]),
 ("Что обязательно для проверки эффекта прямо в Studio?", ["Крупный живой preview и камера", "Play / pause / loop / скорость", "Перемотка и точный момент времени", "Скрыть слои и сравнить варианты", "Сохранить, открыть, Undo / Redo"]),
 ("Где провести границу языков? Пояснение: C++ — исполнение и native editor; Java может быть Android-оболочкой; Python — подготовкой/инструментами. Текущая система смешанная, не полностью C++.", ["VFX и граф C++; Java только Android", "Вся основная логика C++; минимум Java", "Сначала разложить текущие части и согласовать", "Напишу свою границу"]),
 ("Насколько приложение должно обходиться без Termux и внешних помощников?", ["Создание и preview полностью в приложении", "Помощники только для подготовки ассетов", "Пока допустимы отдельные инструменты", "Точно зафиксировать конечный и временный варианты"]),
 ("Как показывать прогресс, чтобы было понятно и не вводило в заблуждение?", ["Список функций: сделано / осталось", "Крупные этапы + конкретные подпункты", "Короткое видео после законченного пакета", "Отдельно код, телефон, визуальная приёмка", "Нужны заранее фиксированные границы этапа"]),
 ("Какая проверка должна закрывать первый законченный этап? Отметь нужное и допиши конкретный пример.", ["Я создаю разные эффекты без кода", "Агент создаёт по новому заданию без патча движка", "Материалы и модули переиспользуются", "Smoke / fire / slash соответствуют референсам", "Проект сохраняется и воспроизводится"]),
 ("Какие решения агент может принимать сам, а где должен спросить?", ["Сам чинит понятные баги и проверяет", "Сам выбирает разрешённых доноров", "Смена архитектуры — только со мной", "Новый scope / большие загрузки — спросить", "Промежуточный визуальный выбор — со мной"]),
 ("Что точно НЕ делать в ближайшем этапе? Не будем молча расширять задачу.", ["Полный Niagara", "Физика / gameplay / Blueprint всей игры", "Финальный дизайн и APK", "Бесконечные тесты без результата", "Допишу свои ограничения"]),
 ("Что я ещё не спросил? Пришли любые мысли, противоречия, опасения или дополнительные референсы. Здесь важнее твои слова, чем кнопки.", []),
]

def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.survey-')
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text); stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

class Api:
    def __init__(self, token): self.token=token
    def call(self, method, **data):
        try:
            body=json.dumps(data).encode()
            req=request.Request('https://api.telegram.org/bot'+self.token+'/'+method,
                data=body, headers={'Content-Type':'application/json'})
            with request.urlopen(req, timeout=35) as stream: result=json.loads(stream.read(4*1024*1024))
        except error.HTTPError as exc: raise RuntimeError('TELEGRAM_HTTP_'+str(exc.code)) from None
        except Exception: raise RuntimeError('TELEGRAM_NETWORK_OR_RESPONSE_ERROR') from None
        if not result.get('ok'): raise RuntimeError('TELEGRAM_API_'+str(result.get('error_code','REJECTED')))
        return result['result']
    def download(self, file_id, target):
        info=self.call('getFile', file_id=file_id); name=info.get('file_path','')
        if not re.fullmatch(r'[A-Za-z0-9_./-]+', name) or '..' in name.split('/'):
            raise RuntimeError('FILE_PATH_REJECTED')
        limit=20*1024*1024
        if info.get('file_size',0)>limit: raise RuntimeError('FILE_OVER_20MIB')
        try:
            with request.urlopen('https://api.telegram.org/file/bot'+self.token+'/'+name, timeout=30) as stream:
                raw=stream.read(limit+1)
        except Exception: raise RuntimeError('FILE_DOWNLOAD_UNAVAILABLE') from None
        if len(raw)>limit: raise RuntimeError('FILE_OVER_20MIB')
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as stream: stream.write(raw)
        return len(raw)

def poll_updates(api,offset,timeout):
    # Telegram remembers an older allowed_updates filter if this is omitted.
    return api.call('getUpdates',offset=offset,timeout=timeout,limit=100,
        allowed_updates=['message','callback_query'])

class Interview:
    def __init__(self, api, chat, directory, export):
        self.api=api; self.chat=chat; self.directory=directory; self.export=export
        path=directory/'state.json'
        self.s=json.loads(path.read_text()) if path.exists() else dict(
            schema='solum.vfx.requirements-interview/v1',run=secrets.token_hex(4),index=0,
            answers={},offset=0,question_messages={},paused=False,started_message=0,extras=[])
        self.s.setdefault('seen_messages',[])
        self.s.setdefault('seen_callbacks',[])
    def answer(self,index=None):
        index=self.s['index'] if index is None else index
        return self.s['answers'].setdefault(str(index),dict(choices=[],texts=[],files=[],skipped=False))
    def save(self):
        atomic(self.directory/'state.json',json.dumps(self.s,ensure_ascii=False,indent=2))
        public=dict(schema=self.s['schema'],status='COMPLETE' if self.s['index']==len(QUESTIONS) else 'IN_PROGRESS',
            answered=sum(bool(a['choices'] or a['texts'] or a['files'] or a['skipped']) for a in self.s['answers'].values()),
            questions=[dict(number=i+1,question=q,**self.s['answers'].get(str(i),{})) for i,(q,_) in enumerate(QUESTIONS)],
            extras=self.s['extras'],notice='Ответы пользователя, НЕ автоматически утверждённый план. VFX разработка на паузе.')
        atomic(self.export/'ANSWERS.json',json.dumps(public,ensure_ascii=False,indent=2))
        lines=[public['notice'],'']
        for item in public['questions']:
            lines += [str(item['number'])+'. '+item['question']]
            lines += ['  ✓ '+v for v in item.get('choices',[])]+['  '+v for v in item.get('texts',[])]
            lines += ['  Файл: '+v.get('name','reference')+'; '+v.get('status','RECORDED') for v in item.get('files',[])]
            if item.get('skipped'): lines.append('  Пока не знаю / пропущено')
            lines.append('')
        lines += ['Дополнения:']+self.s['extras']
        atomic(self.export/'ANSWERS_RU.txt','\n'.join(lines)+'\n')
    def send(self,text,keyboard=None):
        data=dict(chat_id=self.chat,text=text,disable_web_page_preview=True)
        if keyboard is not None: data['reply_markup']=dict(inline_keyboard=keyboard)
        return self.api.call('sendMessage',**data)
    def button(self,label,action,index=None):
        i=self.s['index'] if index is None else index
        return dict(text=label,callback_data=f"sv2:{self.s['run']}:{i}:{action}")
    def show(self):
        i=self.s['index']
        if i==len(QUESTIONS):
            self.send('Опрос завершён. Ответы сохранены. Можно дописать мысли сюда или вернуться назад.\n'
                'Это ещё не готовый план: агент разберёт ответы и уточнит противоречия. Разработка VFX не возобновляется.',
                [[self.button('← Назад','back')]])
            return
        q,options=QUESTIONS[i];a=self.answer()
        rows=[[self.button(('✓ ' if option in a['choices'] else '')+option,'c'+str(j))] for j,option in enumerate(options)]
        rows += [[self.button('✍ Написать / прислать','write')],
            [self.button('← Назад','back'),self.button('Дальше →','next')],
            [self.button('Пока не знаю','skip'),self.button('Пауза','pause')]]
        message=self.send(f'Вопрос {i+1}/{len(QUESTIONS)}\n\n{q}\n\n'
            'Можно несколько вариантов. Можно просто написать ответ, прислать фото, видео, файл или ссылку. '
            'После дополнений нажми «Дальше».',rows)
        self.s['question_messages'][str(message['message_id'])]=i
        if not self.s['started_message']:self.s['started_message']=message['message_id']
        self.save()
    def callback(self,c):
        if str(c.get('message',{}).get('chat',{}).get('id'))!=str(self.chat):return
        if str(c.get('from',{}).get('id'))!=str(self.chat):return
        self.s['callback_received']=self.s.get('callback_received',0)+1
        parts=c.get('data','').split(':')
        if len(parts)!=4 or parts[:2]!=['sv2',self.s['run']]:
            self.save()
            try:self.api.call('answerCallbackQuery',callback_query_id=c['id'],text='Это старая кнопка. Используй последнее сообщение опроса.')
            except RuntimeError:pass
            return
        _,_,index,action=parts
        try:self.api.call('answerCallbackQuery',callback_query_id=c['id'])
        except RuntimeError:pass
        if c['id'] in self.s['seen_callbacks']:return
        if index!=str(self.s['index']):self.save();return
        self.s['seen_callbacks']=(self.s['seen_callbacks']+[c['id']])[-512:]
        if action=='resume':self.s['paused']=False;self.save();self.show();return
        if self.s['paused']:return
        i=self.s['index']
        if action=='back':self.s['index']=max(0,i-1);self.save();self.show();return
        if action=='pause':
            self.s['paused']=True;self.save();self.send('Опрос на паузе, ответы сохранены.',[[self.button('Продолжить','resume')]]);return
        if i>=len(QUESTIONS):return
        a=self.answer()
        if action.startswith('c') and action[1:].isdigit():
            j=int(action[1:]); options=QUESTIONS[i][1]
            if j>=len(options):return
            value=options[j]
            if value in a['choices']:a['choices'].remove(value)
            else:a['choices'].append(value)
            a['skipped']=False;self.save()
            markup=c['message'].get('reply_markup',{})
            for row in markup.get('inline_keyboard',[]):
                for b in row:
                    tag=b.get('callback_data','').split(':')[-1]
                    if tag.startswith('c') and tag[1:].isdigit():
                        option=options[int(tag[1:])];b['text']=('✓ ' if option in a['choices'] else '')+option
            self.api.call('editMessageReplyMarkup',chat_id=self.chat,message_id=c['message']['message_id'],reply_markup=markup)
        elif action=='write':self.send('Напиши своими словами или прикрепи референс обычным сообщением. Можно несколько сообщений, потом «Дальше».')
        elif action in ('next','skip'):
            if action=='skip':a['skipped']=True
            if not (a['choices'] or a['texts'] or a['files'] or a['skipped']):
                self.send('Пока нет ответа. Напиши, выбери вариант, пришли файл или нажми «Пока не знаю».');return
            self.s['index']+=1;self.save();self.show()
    def message(self,m):
        if str(m.get('chat',{}).get('id'))!=str(self.chat) or m.get('message_id',0)<=self.s['started_message']:return
        if m['message_id'] in self.s['seen_messages']:return
        text=m.get('text',m.get('caption',''))[:8000]
        if text in ('/continue','/start','/status'):
            self.s['paused']=False;self.save();self.show();return
        if text=='/pause':
            self.s['paused']=True;self.save();self.send('Ответы сохранены. Для продолжения /continue');return
        if self.s['paused']:self.send('Опрос на паузе. Продолжить: /continue');return
        reply=m.get('reply_to_message',{}).get('message_id')
        i=self.s['question_messages'].get(str(reply),self.s['index'])
        if i>=len(QUESTIONS):
            if text:self.s['extras'].append(text)
            if not any(k in m for k in ('document','video','animation','audio','voice','photo')):
                self.s['seen_messages']=(self.s['seen_messages']+[m['message_id']])[-512:]
                self.save();self.send('Дополнение сохранено.');return
            i=len(QUESTIONS)-1;text=''
        a=self.answer(i)
        if text:a['texts'].append(text);a['skipped']=False
        self.s['seen_messages']=(self.s['seen_messages']+[m['message_id']])[-512:]
        kind=next((k for k in ('document','video','animation','audio','voice','photo') if k in m),None)
        if kind:
            f=m[kind][-1] if kind=='photo' else m[kind]
            entry=dict(kind=kind,file_id=f['file_id'],name=f.get('file_name',kind),size=f.get('file_size',0),status='RECORDED')
            a['files'].append(entry);self.save()
            try:
                if entry['size']>20*1024*1024:raise RuntimeError('FILE_OVER_20MIB_SEND_LINK_OR_SHORT_CLIP')
                used=sum(p.stat().st_size for p in (self.export/'references').glob('*'))
                if used+max(entry['size'],20*1024*1024)>128*1024*1024:raise RuntimeError('REFERENCE_STORAGE_CAP')
                if shutil.disk_usage(self.export).free<512*1024*1024:raise RuntimeError('STORAGE_LOW_REFERENCE_ID_RETAINED')
                suffix=Path(entry['name']).suffix.lower()
                if not re.fullmatch(r'\.[a-z0-9]{1,8}',suffix):suffix='.jpg' if kind=='photo' else '.bin'
                target=self.export/'references'/f"{m['message_id']}_{kind}{suffix}"
                size=self.api.download(entry['file_id'],target)
                entry.update(status='DOWNLOADED',local=str(target.relative_to(self.export)),downloaded_size=size)
            except Exception as exc:
                entry['status']=str(exc) if isinstance(exc,RuntimeError) else 'DOWNLOAD_UNAVAILABLE_ID_RETAINED'
        self.save()
        warning=''
        if kind and entry['status']!='DOWNLOADED':warning='\nФайл не скачан: '+entry['status']+'. Ссылка на файл в Telegram сохранена; можно прислать ссылку или короткую версию.'
        self.send(f'Сохранил к вопросу {i+1}. Можно добавить ещё или нажать «Дальше».'+warning)
    def update(self,u):
        if 'callback_query' in u:self.callback(u['callback_query'])
        elif 'message' in u:self.message(u['message'])
        self.s['offset']=u['update_id']+1;self.save()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state-dir',type=Path,required=True);p.add_argument('--export',type=Path,required=True)
    args=p.parse_args();args.state_dir.mkdir(parents=True,exist_ok=True);args.export.mkdir(parents=True,exist_ok=True)
    config=load_telegram_config();api=Api(config['TELEGRAM_BOT_TOKEN'])
    lockname='telegram-poll-'+hashlib.sha256(config['TELEGRAM_BOT_TOKEN'].encode()).hexdigest()[:16]+'.lock'
    lock=(Path.home()/'.solum'/lockname).open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('SURVEY_POLLER_ALREADY_RUNNING') from None
    if api.call('getWebhookInfo').get('url'):raise RuntimeError('EXISTING_WEBHOOK_NOT_CHANGED')
    chat=api.call('getChat',chat_id=config['TELEGRAM_CHAT_ID'])
    if chat.get('type')!='private':raise RuntimeError('PRIVATE_CHAT_REQUIRED_NO_CHANNEL_SURVEY')
    bot=Interview(api,chat['id'],args.state_dir,args.export)
    # A conflicting long-poll owner returns409: never delete webhook or take it over.
    pending=poll_updates(api,bot.s['offset'],0)
    if any(str(u.get('message',u.get('callback_query',{}).get('message',{})).get('chat',{}).get('id',chat['id']))!=str(chat['id']) for u in pending):
        raise RuntimeError('FOREIGN_CHAT_QUEUE_NOT_CONSUMED')
    bot.save();bot.show();print('SURVEY_READY questions='+str(len(QUESTIONS)),flush=True)
    until=time.monotonic()+72*3600
    while time.monotonic()<until:
        try:updates=poll_updates(api,bot.s['offset'],20)
        except RuntimeError as exc:
            if str(exc) in ('TELEGRAM_HTTP_409','TELEGRAM_API_409'):raise
            print('POLL_TEMPORARILY_UNAVAILABLE',flush=True);time.sleep(5);continue
        for u in updates:
            msg=u.get('message',u.get('callback_query',{}).get('message',{}))
            if msg.get('chat') and str(msg['chat']['id'])!=str(chat['id']):raise RuntimeError('FOREIGN_CHAT_QUEUE_NOT_CONSUMED')
            bot.update(u)
    print('SURVEY_WINDOW_ENDED_ANSWERS_SAVED',flush=True)

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('SURVEY_STOPPED_ANSWERS_SAVED')
    except Exception as exc:
        # Never print urllib exceptions: request URLs contain the bot token.
        print('SURVEY_STOPPED '+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__))
        raise SystemExit(1)
