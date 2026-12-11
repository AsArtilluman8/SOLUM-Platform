"""C3 TXT reference from reviewed contracts,current code and actual examples.

Documentation only. No new API/particle evaluator/renderer/resource generator.
"""
import argparse,ast,hashlib,json,re
from pathlib import Path
from vfx_core_readiness import LAB,ROOT,DOWNLOAD,read,need
from vfx_core_reference_contracts import CONTRACTS

READ_FIRST='''SOLUM VFX CORE — СНАЧАЛА ПРОЧИТАЙТЕ ЭТО

ЗАЧЕМ ЭТОТ СПРАВОЧНИК
Показывает,какой код уже существует,как к нему обращаться и что ещё не подключено.
Это не объявление CORE_READY и не обещание любого AAA-эффекта.
Список требований:111смысловых групп Niagara UE5.1.1 и явных VFX-границ SOLUM.
Внутри групп сохранены исходные операции/варианты. Один пример не закрывает группу.

ГДЕ ИСКАТЬ
INDEX_RU.txt — все карточки по устойчивым ID.
cards/VFX_*.txt — назначение,данные,единицы,время,параметры,реальные места кода,
доступный обычный API или его отсутствие,пример и ограничения.
examples/*.json — небольшие проверяемые источники,не готовые визуальные эффекты.
examples/README_RU.txt — что именно проверяет каждый пример.
Актуальные состояния:канонический core_capabilities.jsonl и TASKS_AND_DEFECTS_RU.txt.
Старые отчёты/числа66/1999/10of17 не являются параллельной очередью этой миссии.

КАК ЧИТАТЬ СТАТУС
CODE_ONLY:найден относящийся код/частичный механизм,но вся группа не принята.
Некоторые операции группы могут ещё полностью отсутствовать в обычном пути.
GAP:зафиксирован конкретный разрыв обычного API/provider/resource/admission пути.
Это не утверждение,что в Filament нет никаких нужных низкоуровневых средств.
VERIFIED:весь согласованный объём группы подтверждён подходящими доказательствами.
Карточка не становится VERIFIED от наличия документа,compiled shader или картинки.

ГРУППА,ПРОФИЛЬ И ПРИМЕР
«Контракт группы» описывает требуемый итоговый объём,часть которого пока отсутствует.
«Как использовать сейчас» и пример описывают только текущий доступный профиль.
Пример-фундамент может показывать хранение float4,не умея вращать quaternion.
Пример sampler не доказывает текущий scene depth. Это подписано в каждой карточке.
Не считать все source-функции доступными через одно похожее поле/имя класса.

ТРИ СУЩЕСТВУЮЩИХ ПРОФИЛЯ ДАННЫХ
1. Recipe/layer/module:immutable SolumVfxRecipe + SolumVfxSystem.
   Обычные изменения идут через уже существующий SolumVfxAuthoringApi.
   RecipeCompiler проверяет реально исполнимые renderer/material/module профили.
2. Construction:solum.vfx.construction/v1 — anchors/phases/layers и retained source.
   Native SourceDocument/SemanticProgram/SourceParticlePrepare подготавливают
   ограниченные поддержанные профили. PathGeometry/ParticleGeometry считают
   живую геометрию в C++;исходник и подготовленные пакеты — не два независимых asset.
3. Stage programme:solum.vfx.stage-programme/v1 — typed attributes/functions/stages.
   Authored production lowerer теперь C++:SolumVfxStageSource/StageShaderCompiler.
   JNI + SolumVfxNativeStageCompiler дают проверенный Compiler provider;Java
   только упаковывает/хеширует неизменяемые bytes,не вычисляет граф/частицы.
   Python gpu_particle_program пока остаётся imported-source/offline/тестовым
   эталоном на время миграции;не добавлять ещё один runtime исполнитель.
   Источник хранится с derived cache;StageProgramme.admit требует trusted compiler
   и точного равенства полученных bytes. Простой пересчёт хеша не разрешает чужой
   непроверенный shader. Native GpuProgramme/SourceGpuBodyResources исполняют его.
   Текущий mesh-port профиль:LOCAL/MESH_VERTICES. Инициализация1раз;UPDATE/EVENT/
   OUTPUT упорядочены внутри принятого update kernel. Это не пять произвольных
   независимых runtime стадий. Population фиксирована в этом authored профиле.
   Default AuthoringApi использует native compiler,если его библиотека доступна.
   available()/availabilityReason() проверяют наличие. Без библиотеки staged
   admission остаётся fail-closed;скрытого Python fallback нет. Обычный default
   API→save/reopen→main C++/GPU consumer проверен в отдельном phone-процессе.
   APK-сборка/упаковка compiler libraries здесь ещё НЕ проверена.

ЧТО ГДЕ ИСПОЛНЯЕТСЯ
Native C++/GPU executor и Filament уже есть;добавлять второй renderer/VM не нужно.
Java admission/immutable data/JNI handles — транспорт/управление,не автоматически
«второй симулятор». Но в текущем коде остаются реальные Java body/event/stateful
вычисления. Они отмечены в обратной карте и требуют осмысленной native-консолидации.
Python — cold import/analysis/lowering/tooling,не clock симуляции внутри кадра.
Native offline ConstructionCompiler и PathResource уже существуют для своих
профилей. Нельзя заново писать их только из-за присутствия Python-координатора.

ОБЫЧНОЕ РЕДАКТИРОВАНИЕ
Используйте текущий AuthoringApi session,а не создавайте собственную историю.
Прочитайте recipe/compiled/documentRevision. Выберите существующий layer/module ID.
Используйте реальный setter из карточки;проверяйте boolean результат и status().
Для замены полного документа используйте expected revision,чтобы не затереть
чужой более свежий документ. Валидация/подготовка завершаются до публикации.
Сохранение/загрузка/undo/redo используют тот же owner. Нельзя сохранять только
готовую картинку или derived shader и терять source/resources.
Low-level renderer/JNI методы требуют текущего Engine/render thread,правильных
материалов/ресурсов и lifetime. Простого вызова из произвольного Python недостаточно.
Сырой JSON stage-programme/v1 нельзя передать вместо SolumVfxConstructionProgram:
это разные типы. Нужны существующая canonical оболочка,admission и ресурсы.
Реальные setters в карточке — точки редактирования родительского recipe,
не обещание вызова всей возможности одним методом.

ЕДИНИЦЫ И ПРОСТРАНСТВА
Обычные recipe/stage — SOLUM,Y-up,метры,секунды,радианы по declared contract.
Импортные UE поля могут оставаться в UE,Z-up,см. Существующий импортный переход:
SOLUM=(UE.Y,UE.Z,-UE.X)*0.01для позиции;ориентации/направления переводятся по своему
контракту,не умножаются как координаты. Source origin/tile — отдельные текущие данные.
Отдельный constructor geometry profile принимает external Z-up метры и выводит
(x,z,-y). Он не является тем же соглашением,что UE source см.
Нельзя применять одну «общую поправку» сразу к обоим профилям.
LOCAL позиция,world position,normal,direction и screen UV различаются.
SpacePose явно сообщает unavailable/invalid;missing socket не превращается в0,0,0.
Положительный nonuniform scale сохранён отдельно для opt-in source TRS consumers;
legacy unit-axis orientation не означает автоматически то же масштабирование.
UV могут выходить за0..1;wrap/filter/uvConvention определяются ресурсом/материалом.
Не переворачивайте V и оси второй раз по внешнему виду картинки.

ВРЕМЯ
World game time,real time,component age,particle age,normalized age и material-local
timer — разные величины. Данные даёт их владелец,не случайный renderer callback.
Source CurveIndex не всегда normalized age. Пауза/reset/deactivation имеют явную
семантику. Upload backpressure означает сохранить непринятый шаг,не потерять dt.
Текущий material-local timer и source world clock не взаимозаменяемы.

РЕСУРСЫ И МАТЕРИАЛЫ
Сначала source/resource hash/тип/роль/размеры,затем cold prepare/upload и binding.
Color SRGB_COLOR и mask/normal/flow LINEAR_DATA не смешиваются по совпавшим bytes.
Current catalog имеет texture/flipbook/mask/mesh/ribbon/material;это не доказательство
наличия grid/volume/audio/skeletal DI. Logical texture ID не означает готовые bytes.
Material graph проверяет все inputs. Actual particle age/SubUV/dynamic0/normal/
scene depth должны быть предоставлены producer/renderer. Default не заменяет binding.
Program,instance,texture и component имеют разные owners/lifetimes. Сначала закрываются
пользователи/instances/children,потом borrowed программы/ресурсы/Engine.
Imported DepthFade/refraction/ribbon/surface math уже есть. Обычный authored путь
уже,чем импортный/proof provider;расширять нужно установленную границу,не рисовать
новую имитацию эффекта по имени Warrior/Ultimate.

ОГРАНИЧЕНИЯ — РАЗНЫЕ ПРОФИЛИ,НЕ ОДИН ОБЩИЙ MAX
Canonical system:24слоя;обычный compiler дополнительно ограничивает бюджеты
128элементов слоя/256состояний и512output quads для проверяемого surface-профиля.
Authored stage source:до64KiB,256attributes,512expanded instructions в принятом
профиле;native resource capacity<=4096,fieldCount<=256. Это не FPS-гарантия.
Authored material:64nodes,16scalar parameters;действующие texture/resource job
ограничения проверяются существующими owners. Каждый import/profile имеет свои caps.
Нельзя молча уменьшать число частиц/слоёв или выключать материал ради PASS.

ПРОВЕРИТЬ ПРИМЕРЫ
Из корня проекта:python -B tools/vfx_core_reference_examples.py --check
Это вызывает реальные cold Python entrypoints,проверяет source immutability,
пишет компактные JSON примеры и receipt. Renderer/Java/NDK/GPU не запускаются,
shader binaries не собираются. Часть примеров проверяет только building block.
Для готовности ядра затем нужны native execution,активные ресурсы/фазы/взаимодействия,
сложные эффекты/heldout задачи/устойчивость и реальный пользовательский visual verdict.

ПРАВИЛО ДЛЯ СЛЕДУЮЩЕГО АГЕНТА
Найдите capability ID -> прочтите карточку -> actual owner/callers -> retained proof.
Проверьте выбранный профиль и изменённые зависимости. Старое evidence переиспользуйте
только в точном scope. Исправляйте общий boundary. Обновляйте эту же запись/справочник.
C1/C2 уже завершены,не начинайте inventory/аудит заново. Во время C3 не чините
runtime и не уходите в UI/MCP/ML. После справочника — shared C4пакеты.
'''

def api_reference(name,text):
    pattern=r'\bpublic\s+[A-Za-z0-9_<>,.\[\] ?]+\b'+re.escape(name)+r'\s*\([^)]*\)'
    match=re.search(pattern,text);need(match is not None,'DOC_NO_SUCH_ORDINARY_API:'+name)
    return dict(method=name,signature=' '.join(match[0].split()),line=text[:match.start()].count('\n')+1,
        path='apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxAuthoringApi.java')

def readable_ru(text):
    # TXT presentation only;never alter machine JSON/source identity or IDs.
    text=re.sub(r'(?<=\d)(?=[А-Яа-яЁё])',' ',text)
    return re.sub(r'([,;:])(?=[А-Яа-яЁё])',r'\1 ',text)

def refresh_source_change(change_path):
    """Explicit C4 delta only;preserve old evidence,never raise availability.

    A reviewed implementation receipt pins both old and new source hashes.
    Marker line refresh is navigation,not re-certification of untouched source.
    """
    p,groups=read();need(p['active_stage']=='C4','C4_SOURCE_REFRESH_ONLY')
    change_path=Path(change_path).resolve()
    need(change_path.parent==(LAB/'evidence').resolve(),'C4_CHANGE_RECEIPT_SCOPE')
    change=json.loads(change_path.read_bytes())
    need(change.get('status')=='CORE_C4_PARTIAL_IMPLEMENTATION_PROOF' and change.get('whole_group_credit')==0,'C4_EXPLICIT_DELTA_NOT_ACCEPTANCE')
    sources=change['changed_sources'];texts={}
    for name,d in sources.items():
        raw=(ROOT/name).read_bytes();need(hashlib.sha256(raw).hexdigest()==d['after_sha256'],'C4_CHANGE_SOURCE_DRIFT:'+name)
        texts[name]=raw.decode()
    archive=LAB/'archive'/('c4_'+change_path.stem);archive.mkdir(parents=True,exist_ok=True)
    registry=Path(p['canonical_registry']);reverse=LAB/'core_code_inventory_review.jsonl'
    # Idempotent refresh preserves the first old map,not the updated one.
    for source in (registry,reverse):
        target=archive/source.name
        if not target.exists():target.write_bytes(source.read_bytes())
    def ref_update(ref):
        name=ref['path']
        if name not in sources:return
        d=sources[name];need(ref['sha256']in(d['before_sha256'],d['after_sha256']),'C4_UNREVIEWED_INTERVENING_SOURCE:'+name)
        ref['marker']=change.get('marker_replacements',{}).get(name,{}).get(ref['marker'],ref['marker'])
        text=texts[name];need(ref['marker']in text,'C4_MARKER_REMOVED_REQUIRES_REVIEW:'+name)
        ref.update(sha256=d['after_sha256'],line=text[:text.index(ref['marker'])].count('\n')+1)
    byid={g['id']:g for g in groups}
    for group in groups:
        for ref in group['owner_assessment']['source_refs']:ref_update(ref)
    for identity,update in change['capability_updates'].items():
        assessment=byid[identity]['owner_assessment']
        history=assessment.setdefault('implementation_changes',[])
        if not any(h['receipt']==str(change_path)for h in history):
            history.append(dict(receipt=str(change_path),previous_finding=assessment['reviewed_finding'],
                previous_supported_ops=assessment.get('supported_authored_op_names',[]),previous_remaining=assessment.get('remaining',[]),
                scope=change.get('implementation_scope','PARTIAL_AUTHORED_TYPED_MATH_ONLY_NOT_WHOLE_GROUP_ACCEPTANCE')))
        assessment['reviewed_finding']=update['finding']
        assessment['supported_authored_op_names']=update['supported_authored_op_names']
        if 'remaining'in update:
            need(isinstance(update['remaining'],list)and all(isinstance(v,str)and v for v in update['remaining']),
                'C4_REMAINING_EXPLICIT_LIST_REQUIRED')
            assessment['remaining']=update['remaining']
        if not any(r['path']==str(change_path)for r in assessment['retained_evidence']):
            assessment['retained_evidence'].append(dict(path=str(change_path),scope=update['finding']))
    for identity in change.get('consumer_updates',[]):
        a=byid[identity]['owner_assessment']
        a['consumer']['fixture_connection']=change['canonical_consumer'].get('fixture_connection','CURRENT_TWO_MESH_GENERIC_LOCAL_COMPILER_CANONICAL_RESTORE_GPU_PROOF_NOT_PACKAGED_APP')
        if 'ordinary_connection'in change['canonical_consumer']:a['consumer']['ordinary_connection']=change['canonical_consumer']['ordinary_connection']
        a['consumer']['fixture_evidence']=change['canonical_consumer']['path']
        a['owner'].update(change.get('owner_additions',{}))
        if change.get('replaced_remaining_prefix'):
            a['remaining']=[change['replacement_remaining']if s.startswith(change['replaced_remaining_prefix'])else s for s in a['remaining']]
        for prefix,replacement in change.get('remaining_replacements',{}).items():
            a['remaining']=[replacement if s.startswith(prefix)else s for s in a['remaining']]
        if not any(r['path']==str(change_path)for r in a['retained_evidence']):
            a['retained_evidence'].append(dict(path=str(change_path),scope=change['canonical_consumer']['scope']))
    for identity,refs in change.get('source_ref_additions',{}).items():
        current=byid[identity]['owner_assessment']['source_refs']
        for ref in refs:
            text=(ROOT/ref['path']).read_text();need(hashlib.sha256(text.encode()).hexdigest()==ref['sha256']and ref['marker']in text,'C4_ADDED_SOURCE_REF_DRIFT')
            if not any(r['path']==ref['path']and r['marker']==ref['marker']for r in current):current.append(ref)
    rows=[json.loads(line)for line in reverse.read_text().splitlines()if line.strip()]
    existing={r['path']for r in rows}
    for row in change.get('code_role_additions',[]):
        need(hashlib.sha256((ROOT/row['path']).read_bytes()).hexdigest()==row['sha256'],'C4_NEW_CODE_ROLE_SOURCE_DRIFT')
        if row['path']not in existing:rows.append(row);existing.add(row['path'])
    for row in rows:
        if row['path']not in sources:continue
        text=texts[row['path']];row['lines']=len(text.splitlines())
        row['sha256']=sources[row['path']]['after_sha256']
        for ref in row.get('role_evidence',[]):ref_update(ref)
        for ref in row.get('source_refs',[]):ref_update(ref)
        if row['path'].endswith('.py'):
            row['declared_api']=[dict(kind=type(n).__name__,line=n.lineno,name=n.name)
                for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
        row['latest_source_delta_receipt']=str(change_path)
    for target,values in ((registry,groups),(reverse,rows)):
        temporary=target.with_suffix(target.suffix+'.tmp')
        temporary.write_text(''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n'for r in values));temporary.replace(target)

def generate(current=False):
    p,groups=read();need(p['active_stage']==('C4'if current else'C3'),'REFERENCE_STAGE_SCOPE')
    need({g['identity']for g in groups}==set(CONTRACTS),'DOC_CONTRACT_COVERAGE')
    example_receipt='evidence/core_c4_examples_current.json'if current else'evidence/core_c3_examples.json'
    examples=json.loads((LAB/example_receipt).read_text())
    need(examples['count']==(22 if current else 18) and not examples['renderer_started'],'DOC_EXAMPLES_RECEIPT')
    by_example={r['id']:r for r in examples['checks']}
    facade_path=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxAuthoringApi.java'
    facade=facade_path.read_text();facade_hash=hashlib.sha256(facade.encode()).hexdigest()
    folder=DOWNLOAD/'CORE_REFERENCE_RU';cards=folder/'cards';cards.mkdir(parents=True,exist_ok=True)
    index=['SOLUM VFX CORE — СПРАВОЧНИК ВОЗМОЖНОСТЕЙ','Сначала CORE_READ_FIRST_RU.txt. Статусы относятся к текущему коду,не к обещанному финалу.',
        'Смысловых групп:111. C1/C2/C3 завершены;C4 общая реализация в работе. CORE_READY не объявлен.'if current else
        'Смысловых групп:111. C1/C2 завершены;C3документация проходит проверку. CORE_READY не объявлен.','',
        'ЧАСТИЧНЫЕ МЕХАНИЗМЫ — CODE_ONLY,не полная готовность']
    gap=[];verified_index=[];snapshot={};written=[]
    for group in groups:
        identity=group['identity'];contract=CONTRACTS[identity];assessment=group['owner_assessment'];example=by_example[contract['example_id']]
        api=[api_reference(name,facade) for name in contract['ordinary_api']]
        missing=group['status']=='GAP';verified=group['status']=='VERIFIED'
        # GAP cards may mention schema owner but must not invent an available API.
        if missing:api=[]
        source_refs=assessment['source_refs']
        for ref in source_refs:
            if ref['path']not in snapshot:
                raw=(ROOT/ref['path']).read_bytes();snapshot[ref['path']]=(hashlib.sha256(raw).hexdigest(),raw.decode())
            digest,text=snapshot[ref['path']]
            need(digest==ref['sha256']and ref['marker']in text,'DOC_SOURCE_ASSESSMENT_STALE:'+ref['path'])
        card_path=cards/(group['id']+'.txt')
        status_ru='ПОДТВЕРЖДЕНА ПОЛНАЯ ГРУППА В ЗАФИКСИРОВАННОМ КОНТРАКТЕ'if verified else 'ПРОБЕЛ ОБЫЧНОГО ПУТИ'if missing else'ЧАСТИЧНЫЙ КОД;ВСЯ ГРУППА НЕ ПОДТВЕРЖДЕНА'
        lines=[group['id']+' — '+group['definition_ru'],'','СТАТУС',status_ru,
            (assessment['reviewed_finding']if verified else 'У этой группы есть конкретный разрыв обычного пути.'if missing else 'CODE_ONLY не гарантирует даже один общий готовый API всей группы. Смотрите точный профиль ниже.'),
            '', 'НАЗНАЧЕНИЕ',group['definition_ru'],
            '', 'КОНТРАКТ ГРУППЫ — ОБЪЁМ ДЛЯ ЗАКРЫТИЯ,НЕ ЗАЯВЛЕНИЕ РЕАЛИЗАЦИИ',
            'Входы: '+contract['inputs_ru'],'Выходы: '+contract['outputs_ru'],
            'Единицы/пространство: '+contract['units_ru'],'Время: '+contract['time_ru'],
            'Параметры/различия: '+contract['parameters_ru'],'','КАК ИСПОЛЬЗОВАТЬ СЕЙЧАС',assessment['reviewed_finding']if verified else contract['notes_ru']]
        if missing:lines+=['Обычный вызов полной возможности сейчас недоступен. Нельзя обходить admission или подставлять данные по умолчанию ради видимого результата.']
        elif api:
            lines+=['Ниже реальные setters родительского recipe в AuthoringApi,не специальный вызов всей этой возможности. Имя метода не обещает все перечисленные source-варианты.',
                'Сначала выберите действительный layer/module ID и профиль;проверяйте возвращаемое значение/status().']
        elif verified:lines+=['Путь обычного native source -> canonical asset -> AuthoringApi -> C++/GPU consumer и исходные варианты зафиксированы в whole_group_acceptance канонической записи.']
        else:lines+=['Полного обычного пользовательского вызова здесь не документируется. Есть внутренние механизмы/данные,которые ещё нужно связать с общим API.']
        if api:
            lines+=['','РЕАЛЬНЫЕ МЕТОДЫ ОБЫЧНОГО ФАСАДА']
            for method in api:lines += [method['signature'],method['path']+':'+str(method['line'])]
            lines+=['Java-фасад и renderer-thread исполнения не запускались проверкой документации. Сигнатуры сверены с текущим исходником;runtime evidence указывается отдельно.']
        if any(method['method']=='setConstructionProgram'for method in api):
            lines+=['setConstructionProgram принимает canonical SolumVfxConstructionProgram,не сырой JSON stage/v1. Компиляция примера ниже не выполняет автоматическую упаковку/публикацию в приложении.']
        if missing:
            lines+=['','ПРИМЕР ПОЛНОЙ ВОЗМОЖНОСТИ',
                'Пока отсутствует вместе с обычным подключением этой возможности. Проверенные общие JSON-примеры находятся в examples,но не заменяют этот отсутствующий API.',
                'Не выдавать рабочий тест хранения int/позиции/текстуры за тест этой функции. Установленная граница указана в коде ниже.']
        else:lines+=['','ПРИМЕР ДОСТУПНОГО BUILDING BLOCK — НЕ ДОКАЗАТЕЛЬСТВО ВСЕЙ ГРУППЫ',
            example['example_path'],example['scope_ru'],
            'Проверка:python -B tools/vfx_core_reference_examples.py --check',
            'Проверенный entrypoint:'+('ueassettool.gpu_particle_program.compile_authored_gpu_programme'if example['kind']=='stage'else 'vfx_material_program.compile_program'if example['kind']=='material'else 'ueassettool.curve_lut.compile_curve_lut'),
            'Scope:только cold source/contract lowering;без shader binary/native/GPU исполнения.']
        lines+=['', 'ДЕЙСТВИТЕЛЬНЫЕ МЕСТА КОДА/ГРАНИЦЫ',
            *[ref['path']+':'+str(ref['line'])+' — '+ref['marker'] for ref in source_refs],
            '', 'ВЛАДЕЛЬЦЫ/СВЯЗИ',
            *[k+':'+v for k,v in assessment['owner'].items()],
            'У GAP строки выше — существующие зависимости/места расширения,не реализованная отсутствующая функция.',
            '', 'ОГРАНИЧЕНИЯ И ДОКАЗАТЕЛЬСТВА',
            ('Все source-члены этой группы приняты;это НЕ приёмка всего ядра,AAA-качества или всех платформ. См. точные доказательства whole_group_acceptance.'if verified else 'Все source-члены группы пока НЕ приняты. Нельзя расширять узкое evidence на весь renderer/backend/платформу.'),
            'Подробный факт сверки и оставшиеся причины:CORE_CODE_MAP_RU.txt и core_capabilities.jsonl#'+group['id'],
            'Сохранённые доказательства (читать их scope,не только PASS):',
            *[r['path'] for r in assessment['retained_evidence']],
            'Проверка примера:'+example_receipt+' — '+example['id'],
            '', 'ИСХОДНЫЕ ВАРИАНТЫ',
            'Согласованная revision1;source commit:'+group['source_commit'],
            'Именованных вариантов/границ:'+str(len(group['variants']))+'. Полный состав и provenance в канонической записи,не терять их при группировке.',
            *[v['identity'] for v in group['variants'][:12]],
            '', 'ПРАВИЛО ИЗМЕНЕНИЯ',
            'Использовать действующего владельца;проверить реально активные producer/material/resource/space/time зависимости.',
            'Общее расширение и обновление этой же карточки — в C4. Не делать branch по имени эффекта,второй renderer/clock/undo stack.']
        text=readable_ru('\n'.join(lines)+'\n');card_path.write_text(text)
        doc=dict(state='CURRENT_C4_DELTA_REVIEW_REQUIRED'if current else'DRAFT_REVIEW_REQUIRED',revision=2 if current else 1,path=str(card_path),sha256=hashlib.sha256(text.encode()).hexdigest(),
            contract=contract,api=api,api_source_sha256=facade_hash,example_id=example['id'],
            example_scope='UNAVAILABLE_FULL_FEATURE;COMMON_EXAMPLE_NOT_A_SUBSTITUTE'if missing else'COLD_BUILDING_BLOCK_NOT_CAPABILITY_ACCEPTANCE',example_receipt=example_receipt,
            current_availability=group['status'],source_snapshot_refs=source_refs)
        group['documentation']=doc;written.append(dict(id=group['id'],path=str(card_path),sha256=doc['sha256']))
        (gap if missing else verified_index if verified else index).append(group['id']+' — '+group['definition_ru']+' -> cards/'+card_path.name)
    index+=['','ПОДТВЕРЖДЁННЫЕ ПОЛНЫЕ ГРУППЫ — VERIFIED',*verified_index,
        '','ПРОБЕЛЫ ОБЫЧНОГО ПУТИ — GAP',*gap,'','Возможности не равны затратам времени;число карточек не означает готовность ядра.',
        'Канонический реестр:'+p['canonical_registry'],'Доказательства документации:'+str(LAB/example_receipt)]
    (folder/'INDEX_RU.txt').write_text(readable_ru('\n'.join(index)+'\n'));(folder/'CORE_READ_FIRST_RU.txt').write_text(readable_ru(READ_FIRST))
    (folder/'examples'/'README_RU.txt').write_text('ПРИМЕРЫ COLD-КОНТРАКТОВ,НЕ ГОТОВЫЕ ЭФФЕКТЫ\n\n'+
        '\n\n'.join(r['id']+'.json\n'+r['scope_ru']for r in examples['checks'])+
        '\n\nПроверка:python -B tools/vfx_core_reference_examples.py --check\nRenderer/GPU/shader binaries не запускались. JSON можно читать и менять по поддержанной схеме;сам файл не подключает недостающий runtime/provider.\n')
    out=Path(p['canonical_registry']);temp=out.with_suffix('.jsonl.tmp')
    with temp.open('w')as stream:
        for g in groups:stream.write(json.dumps(g,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(out)
    if current:
        from vfx_core_finalize_mapping import render_code_map
        prior=json.loads((LAB/'evidence/core_c2_mapping_closure.json').read_bytes())
        render_code_map(groups,LAB/'core_code_inventory_review.jsonl',prior['important_findings'],current=True)
    receipt=dict(owner='CORE5_C3_REFERENCE_DRAFT',status='REFERENCE_DRAFT_NOT_STAGE_PASS',cards=len(written),
        paths=written,actual_ordinary_methods=sorted({method['method']for g in groups for method in g['documentation']['api']}),
        example_count=examples['count'],source_profiles='recipe/construction/stage separately explained',
        remaining='Semantic self-review card units/availability/API/example relevance and negative documentation controls before C3completion',
        engine_implementation_credit=0)
    (LAB/'evidence'/('core_c4_reference_current.json'if current else'core_c3_reference_draft.json')).write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k]for k in ('status','cards','example_count','engine_implementation_credit')}))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--generate',action='store_true',required=True)
    parser.add_argument('--refresh-current',type=Path,help='C4 reviewed source delta receipt;preserve historical C3 evidence')
    parser.add_argument('--current',action='store_true',help='Regenerate C4 availability from already reviewed source map,not a new source audit')
    args=parser.parse_args()
    if args.refresh_current:refresh_source_change(args.refresh_current)
    generate(current=bool(args.refresh_current)or args.current)
