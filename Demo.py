from idiomas import tr

from Partidas import backup,begin_trial,rollback,restore,candidate,history
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as temp:
    base=Path(temp)
    for name in ('PC','Legion','Copias'): (base/name).mkdir()
    pc,legion=[dict(save=str(base/name),cloud=str(base/'Copias')) for name in ('PC','Legion')]
    save=base/'PC'/'slot.sav'
    save.write_bytes(tr('Nivel 5').encode())
    backup(pc)
    print(tr('1. PC guardó el nivel 5 en una carpeta temporal compartida.'))
    restore(legion,candidate(legion))
    slot=base/'Legion'/'slot.sav'
    print(tr('2. Legion Go recuperó la partida.'),slot.read_text(encoding='utf-8'))
    begin_trial(legion)
    slot.write_bytes(tr('Nivel 6 experimental').encode())
    print(tr('3. Partida de prueba.'),slot.read_text(encoding='utf-8'))
    rollback(legion)
    print(tr('4. Al deshacer la prueba volvimos a'),slot.read_text(encoding='utf-8'))
    slot.write_bytes(tr('Nivel 7').encode())
    backup(legion)
    restore(pc,candidate(pc))
    assert save.read_bytes()==tr('Nivel 7').encode() and len(history(pc))==2
    print(tr('5. La PC recuperó el nivel 7. Quedaron dos versiones en el historial.'))
print(tr('Demostración completa. Se eliminaron los datos temporales.'))
