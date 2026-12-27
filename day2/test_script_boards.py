import tempfile
import unittest
from pathlib import Path

from PIL import Image

from day2.script_boards import narration_focus, frame_clock, metrics, fixture_chart, recent_chart
from day2.test_script_presentation import schedule
from day2.script_video import encode
from video_studio.media_packager import run, duration, probe


class BoardTests(unittest.TestCase):
    def test_word_boundaries_drive_specific_stat_and_club_highlights_late_in_speech(self):
        content=metrics('Snapshot',[
            ('points','Total points',100,'points'),('ownership','Owned by','25%','owned by')])
        content+='<tr data-focus="club" data-cue="Example United"></tr>'
        cues=[dict(text=t,start=s) for t,s in [('Points',.4),('are',.7),('100',1.),('Owned',6.1),('by',6.4),('25',6.5),('Example',10.2),('United',10.5)]]
        events=narration_focus(content,cues)
        self.assertEqual(events,[dict(start=.4,target='points'),dict(start=6.1,target='ownership'),dict(start=10.2,target='club')])
        clock=frame_clock(12,30,events)
        self.assertIn(10.2,clock)
        self.assertLess(len(clock),60)  # Correct holds, rather than thousands of identical 4K frames.
        self.assertEqual(narration_focus(content,[dict(text='Unrelated',start=1.)]),[])

    def test_forecast_chart_preserves_double_blank_and_six_week_values(self):
        row=schedule(1,1,2.5,double=True)
        row['weeks'][1].update(status='blank',fixtures=[],xpts=0.)
        content=fixture_chart(row,{},'Example Player')
        self.assertEqual(content.count('class="forecast-column"'),6)
        self.assertEqual(content.count('2.4 xPts'),6)  # Two fixtures plus four ordinary weeks.
        self.assertIn('BLANK',content)
        self.assertIn('4.8',content)
        self.assertIn('0.0</strong>',content)
        self.assertNotIn('nan',content)

    def test_expected_points_labels_use_exactly_one_decimal_without_changing_model_data(self):
        import copy,re
        row=schedule(1,1,2.5)
        values=[4.123456789,3.9999999,0.,-1.23456789,5.,7.654321]
        for week,value in zip(row['weeks'],values):week['xpts']=value
        original=copy.deepcopy(row)
        content=fixture_chart(row,{},'Example Player')
        labels=re.findall(r'class="chart-value">([^<]+)',content)
        self.assertEqual(labels,['4.1','4.0','0.0','-1.2','5.0','7.7'])
        self.assertEqual(row,original)

    def test_negative_points_have_signed_bars_and_valid_positive_css_heights(self):
        from day2.script_boards import point_bar
        import re
        for value in (-3,0,5):
            content=point_bar(value,[-3,0,5])
            self.assertIn(f'>{value}</strong>',content)
            self.assertIn('zero-line',content)
            self.assertNotIn('height:-',content)
            if value<0:self.assertIn('forecast-bar negative',content)
        self.assertNotEqual(point_bar(-3,[-3,0,5]),point_bar(0,[-3,0,5]))

    def test_minutes_phrase_cannot_trigger_expected_points_highlight(self):
        from day2.script_boards import forecast_board
        values=dict(next_mins=80,next_xpts=5.2,next5_xpts=24.)
        content=forecast_board({}, {},'BUY',values)
        cues=[dict(text=t,start=s) for t,s in [('80',0.),('minutes',.4),('next',.7),('gameweek',1.),('Expected',2.),('points',2.3)]]
        events=narration_focus(content,cues)
        self.assertEqual(events,[dict(start=.4,target='next_mins'),dict(start=2.,target='next_xpts')])

    def test_variable_frame_holds_change_at_spoken_event_and_keep_audio_duration(self):
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp);frames=[]
            for i,color in enumerate(('red','green','blue')):
                p=temp/f'{i}.png';Image.new('RGB',(160,90),color).save(p);frames.append(p)
            audio=temp/'speech.wav'
            run('ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=600:sample_rate=48000','-t','3',str(audio))
            output=temp/'scene.mp4'
            encode(frames,audio,output,10,160,90,3.,frame_times=[0.,.8,2.2])
            self.assertAlmostEqual(duration(probe(output)),3.,delta=.1)
            import subprocess
            for at,channel in ((.5,0),(1.6,1),(2.7,2)):
                raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(at),'-i',str(output),'-frames:v','1',
                    '-vf','crop=2:2:10:10,format=rgb24','-f','rawvideo','-'])
                self.assertGreater(raw[channel],100)
                self.assertGreater(raw[channel],max(raw[(channel+1)%3],raw[(channel+2)%3])*2)


if __name__=='__main__':unittest.main()
