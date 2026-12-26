const identity = {projectId:'edb1b0924829f616d554c953e3e220deceb6064990e4d22b15e825f82294a904',
    schematicName:'Schematic1_1', pageName:'P1', primitiveId:'bfd895c4abf010c1'};
const before = await eda.sch_SourcePrimitiveComponent.get(identity);
if (!before?.ok) throw Error(JSON.stringify(before));
const current = before.value;
const renamed = await eda.sch_SourcePrimitiveComponent.update({...identity, designator:'R902'});
if (!renamed?.ok) throw Error(JSON.stringify(renamed));
const checked = await eda.sch_SourcePrimitiveComponent.get(identity);
if (!checked?.ok || checked.value.designator !== 'R902') throw Error('renumber verification failed: '+JSON.stringify(checked));
const saved = await eda.sch_SourceDocument.waitForPersistReady({projectId:identity.projectId});
return {before:current, renamed:renamed.value, after:checked.value, saved:saved.value};
