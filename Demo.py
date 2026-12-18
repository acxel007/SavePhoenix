"""Ejercicio independiente. No abre perfiles reales ni usa internet."""
from Partidas import backup,begin_trial,rollback,restore,candidate,history
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as temp:
    base=Path(temp)
    for name in ('PC','Legion','Copias'): (base/name).mkdir()
    pc,legion=[dict(save=str(base/name),cloud=str(base/'Copias')) for name in ('PC','Legion')]
    save=base/'PC'/'slot.sav'
    save.write_bytes(b'Nivel 5')
    backup(pc)
    print('1. PC guardó el nivel 5 en una carpeta temporal compartida.')
    restore(legion,candidate(legion))
    slot=base/'Legion'/'slot.sav'
    print('2. Legion Go recuperó la partida.',slot.read_text())
    begin_trial(legion)
    slot.write_bytes(b'Nivel 6 experimental')
    print('3. Partida de prueba.',slot.read_text())
    rollback(legion)
    print('4. Al deshacer la prueba volvimos a',slot.read_text())
    slot.write_bytes(b'Nivel 7')
    backup(legion)
    restore(pc,candidate(pc))
    assert save.read_bytes()==b'Nivel 7' and len(history(pc))==2
    print('5. La PC recuperó el nivel 7. Quedaron dos versiones en el historial.')
print('Demostración completa. Se eliminaron los datos temporales.')
