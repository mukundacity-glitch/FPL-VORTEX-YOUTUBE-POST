import unittest
from video_studio.speech_sync import row_mentions, ranked_focus_stages


class SpeechSyncTests(unittest.TestCase):
    def test_timed_focus_on_actual_names_with_all_rows_preserved(self):
        rows=[{'name':'Calvert-Lewin','player_id':1},{'name':'João Pedro','player_id':2},
              {'name':'Isak','player_id':3},{'name':'Wirtz','player_id':4},{'name':'Haaland','player_id':5}]
        cues=[{'start':0.2,'text':'Welcome'},{'start':1.23,'text':'Calvert'},
              {'start':1.5,'text':'Lewin'},{'start':3.12,'text':'Joao'},
              {'start':3.6,'text':'Pedro'},{'start':6.4,'text':'Isak'}]
        roster={'elements':[],'teams':[]}
        self.assertEqual(row_mentions(rows,cues,roster),{0:1.23,1:3.12,2:6.4})
        stages,audit=ranked_focus_stages(rows,cues,roster,start=0,seconds=5,fps=10)
        self.assertEqual([rank for rank,_ in stages],[None,0,1])
        self.assertAlmostEqual(sum(length for _,length in stages),5)
        self.assertAlmostEqual(stages[0][1],1.3)
        self.assertEqual(audit,dict(top_five_named=3,top_five_focused=2,top_five_expected=5))
        self.assertEqual(len(rows),5)

    def test_ambiguous_and_missing_names_are_not_guessed(self):
        rows=[dict(name='Silva',player_id=1),dict(name='Silva',player_id=2)]
        self.assertEqual(row_mentions(rows,[dict(start=0,text='Silva')],{}),{})
        stages,audit=ranked_focus_stages(rows,[dict(start=0,text='Silva')],{},start=0,seconds=3,fps=30)
        self.assertEqual(stages,[(None,3.)])
        self.assertEqual(audit['top_five_focused'],0)

    def test_out_of_order_timestamps_rejected(self):
        with self.assertRaises(ValueError):
            row_mentions([dict(name='Isak')],[dict(start=2,text='Isak'),dict(start=1,text='then')],{})

    def test_full_official_player_name_and_team_identity(self):
        rows=[dict(name='DCL',player_id=1),dict(name='Manchester United',team_id=2)]
        roster={'elements':[dict(id=1,web_name='Calvert-Lewin',first_name='Dominic',second_name='Calvert-Lewin')],
                'teams':[dict(id=2,name='Man Utd')]}
        cues=[dict(start=0,text='Dominic'),dict(start=.3,text='Calvert-Lewin'),
              dict(start=2,text='Man'),dict(start=2.4,text='Utd')]
        self.assertEqual(row_mentions(rows,cues,roster),{0:0.,1:2.})
