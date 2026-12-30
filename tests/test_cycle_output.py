import os
from pathlib import Path
import tempfile
import subprocess
import unittest


class CycleOutput(unittest.TestCase):
    def test_cycle(self):
        script=Path(__file__).resolve().parents[1]/'sources/bcm-components/bcm-toolkit/bin/audio-control'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('id','awk','python3','bash'):
                (root/name).symlink_to('/usr/bin/'+name)
            for name in ('wpctl','pactl'):
                path=root/name
                path.write_text("""#!/bin/bash
echo "$@" >> log
case "$*" in
'list short sinks') [[ $MODE = empty ]] || printf '1 A\\n2 sink-sunshine-test\\n3 B\\n';;
'get-default-sink') echo A;;
*json*) if [[ $MODE = bad ]]; then echo broken
elif [[ $MODE = empty ]]; then echo '[]'
elif [[ $3 = sinks ]]; then echo '[{"name":"A"},{"name":"internal","properties":{"node.hidden":true}},{"name":"virtual","properties":{"object.id":42}}]'
else echo '[{"index":1},{"index":2,"properties":{"node.dont-move":true}},{"index":3,"properties":{"media.name":"keepalive"}}]'; fi;;
esac
""")
                path.chmod(0o700)
            for mode in ('normal','no-wp','empty','bad'):
                if mode=='no-wp':
                    (root/'wpctl').unlink()
                log=root/'log'
                log.write_text('')
                result=subprocess.run(['/bin/bash',script,'cycle-output'],cwd=root,env=dict(
                    os.environ,PATH=tmp,MODE=mode,BAZZITE_AUDIO_CONTROL_IN_SCOPE='1'),capture_output=True)
                lines=log.read_text().splitlines()
                self.assertEqual(result.returncode,int(mode in ('empty','bad')),result.stderr)
                self.assertEqual('set-default-sink virtual' in lines,mode not in ('empty','bad'))
                self.assertEqual('set-default 42' in lines,mode=='normal')
                self.assertEqual([x for x in lines if x.startswith('move-')],
                                 ['move-sink-input 1 virtual'] if mode in ('normal','no-wp') else [])
