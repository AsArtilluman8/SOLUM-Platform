import json
from pathlib import Path
import tempfile
import unittest
from .solum_vfx_requirements_bot import Interview, QUESTIONS, poll_updates

class FakeApi:
    def __init__(self):self.calls=[];self.number=100
    def call(self,method,**data):
        self.calls.append((method,data))
        if method=='sendMessage':self.number+=1;return dict(message_id=self.number)
        return True
    def download(self,file_id,target):raise RuntimeError('TEST_DOWNLOAD_UNAVAILABLE')

class SurveyTests(unittest.TestCase):
    def test_every_poll_explicitly_requests_callback_updates(self):
        api=FakeApi()
        for timeout in (0,20):
            poll_updates(api,42,timeout)
            method,data=api.calls[-1]
            self.assertEqual(method,'getUpdates');self.assertEqual(data['offset'],42)
            self.assertEqual(data['allowed_updates'],['message','callback_query'])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.api=FakeApi();self.bot=Interview(self.api,7,self.root/'state',self.root/'export');self.bot.show()
    def tearDown(self):self.temp.cleanup()
    def click(self,action,identifier=None,index=None):
        index=self.bot.s['index'] if index is None else index
        self.bot.callback(dict(id=identifier or str(len(self.api.calls)),data=f"sv2:{self.bot.s['run']}:{index}:{action}",
            message=dict(chat=dict(id=7),message_id=101),**{'from':dict(id=7)}))
    def test_one_question_and_choices_custom_reply_next_back(self):
        sent=self.api.calls[0][1];self.assertIn('Вопрос 1/18',sent['text'])
        self.assertNotIn(QUESTIONS[1][0],sent['text'])
        self.click('c0',identifier='one');self.click('c0',identifier='one')
        self.assertEqual(self.bot.answer()['choices'],[QUESTIONS[0][1][0]])
        self.bot.message(dict(chat=dict(id=7),message_id=102,text='Своя важная мысль'))
        self.bot.message(dict(chat=dict(id=7),message_id=102,text='Своя важная мысль'))
        self.assertEqual(self.bot.answer()['texts'],['Своя важная мысль'])
        self.click('next');self.assertEqual(self.bot.s['index'],1)
        self.click('back');self.assertEqual(self.bot.s['index'],0)
        self.assertEqual(self.bot.answer()['texts'],['Своя важная мысль'])
    def test_empty_answer_does_not_advance_skip_and_stale_buttons(self):
        self.click('next');self.assertEqual(self.bot.s['index'],0)
        self.click('skip');self.assertEqual(self.bot.s['index'],1)
        self.click('c0',index=0);self.assertEqual(self.bot.answer()['choices'],[])
    def test_pause_resume_and_durable_reload(self):
        self.click('pause');self.assertTrue(self.bot.s['paused'])
        self.click('skip');self.assertEqual(self.bot.s['index'],0)
        self.click('resume');self.assertFalse(self.bot.s['paused'])
        loaded=Interview(self.api,7,self.root/'state',self.root/'export')
        self.assertEqual(loaded.s,self.bot.s)
        self.assertIn('НЕ автоматически', (self.root/'export/ANSWERS_RU.txt').read_text())
    def test_foreign_chat_does_not_change_answers(self):
        self.bot.message(dict(chat=dict(id=999),message_id=102,text='foreign'))
        self.assertEqual(self.bot.answer()['texts'],[])
    def test_file_failure_retains_reference_and_warns(self):
        self.bot.message(dict(chat=dict(id=7),message_id=102,document=dict(file_id='ref',file_name='example.mp4',file_size=12)))
        entry=self.bot.answer()['files'][0]
        self.assertEqual(entry['file_id'],'ref');self.assertEqual(entry['status'],'TEST_DOWNLOAD_UNAVAILABLE')
        self.assertIn('не скачан',self.api.calls[-1][1]['text'])
    def test_reply_to_earlier_question_keeps_reference_context(self):
        self.click('skip')
        self.bot.message(dict(chat=dict(id=7),message_id=103,text='Дополнение к первому',reply_to_message=dict(message_id=101)))
        self.assertEqual(self.bot.answer(0)['texts'],['Дополнение к первому'])
        self.assertEqual(self.bot.answer(1)['texts'],[])
    def test_complete_stays_draft_and_accepts_more_text(self):
        self.bot.s['index']=len(QUESTIONS);self.bot.save()
        self.bot.message(dict(chat=dict(id=7),message_id=102,text='Ещё мысль'))
        out=json.loads((self.root/'export/ANSWERS.json').read_text())
        self.assertEqual(out['status'],'COMPLETE');self.assertEqual(out['extras'],['Ещё мысль'])

if __name__=='__main__':unittest.main()
