// Public demo identities, deliberately NOT production authentication.
export const ACTORS = [
  {id:'admin', name:'Administrador', role:'admin', index:0, org:0},
  {id:'ana', name:'Ana Martín', role:'patient', index:1, org:0},
  {id:'carlos', name:'Carlos Vega', role:'patient', index:2, org:0},
  {id:'lucia', name:'Lucía Soto', role:'patient', index:3, org:0},
  {id:'garcia', name:'Dr. García', role:'doctor', index:4, org:1, specialty:'general'},
  {id:'lopez', name:'Dra. López', role:'doctor', index:5, org:2, specialty:'general'},
  {id:'martin', name:'Dr. Martín', role:'doctor', index:6, org:3, specialty:'general'},
  {id:'lab', name:'Laboratorio Delta', role:'lab', index:7, org:4},
  {id:'farmacia', name:'Farmacia Norte', role:'pharmacy', index:8, org:5},
  {id:'fabricante', name:'Fabricante Alfa', role:'manufacturer', index:9, org:6},
  {id:'autoridad', name:'Autoridad sanitaria simulada', role:'authority', index:10, org:7},
  {id:'farmacia2', name:'Farmacia Sur', role:'pharmacy', index:11, org:9},
  {id:'ruiz', name:'Dra. Ruiz', role:'doctor', index:12, org:1, specialty:'cardiology'},
];
export const ROLE = {admin:1,patient:2,doctor:3,lab:4,pharmacy:5,manufacturer:6,authority:7};
export const ORGS={0:'Paciente / red',1:'Hospital A',2:'Hospital B',3:'Hospital C',4:'Laboratorio Delta',5:'Farmacia Norte',6:'Fabricante Alfa',7:'Autoridad simulada',9:'Farmacia Sur'};
export const CATALOG = [
 {id:'MED-A',name:'Medicamento A (ficticio)',ingredients:['SUB-A']},
 {id:'MED-B',name:'Medicamento B (ficticio)',ingredients:['SUB-B']},
 {id:'MED-C',name:'Medicamento C (ficticio)',ingredients:['SUB-A','SUB-C']},
 {id:'VAC-A',name:'Vacuna A (ficticia)',ingredients:['SUB-V']},
 {id:'MED-D',name:'Medicamento D (ficticio)',ingredients:['SUB-D']},
];
