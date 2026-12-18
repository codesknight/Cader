import test from 'node:test';
import assert from 'node:assert/strict';
import {createSourceWorklist, sourceDigest, sourceGeometryGroup, sourceGeometryPortReferences} from '@cader/profile';

const box: [number,number,number,number] = [170,80,230,120];
function fixture(points: [number,number][]) {
    const index: any = {source:{sha256:'a'.repeat(64),width:400,height:400},
        tiles:[{owner:[0,0,400,400],view:[0,0,400,400]}],
        items:[{id:'stroke',kind:'path',status:'proposal',points,closed:false,stroke_width:1.25,
            bounds:[Math.min(...points.map(p=>p[0])),Math.min(...points.map(p=>p[1])),Math.max(...points.map(p=>p[0])),Math.max(...points.map(p=>p[1]))],
            owner_point:[200,100],pixel_length:points.slice(1).reduce((n,p,i)=>n+Math.hypot(p[0]-points[i]![0],p[1]-points[i]![1]),0)}]};
    const work=createSourceWorklist(index,'bounded-port-fixture');
    Object.assign(work.items.stroke!,{status:'committed',entity_ids:[1],operation_ids:['acknowledged-old-stroke']});
    return {index,work,scope:{tile:0,crop:{left:160,top:70,width:80,height:60},source_ids:['stroke']}};
}

const cases: {side:string;points:[number,number][];falseCoordinate:number;exterior:[number,number][][]}[] = [
    {side:'right',points:[[230,79],[200,100],[260,100]],falseCoordinate:79,
        exterior:[[[230,79],[230-30/21,80]],[[230,100],[260,100]]]},
    {side:'left',points:[[170,121],[200,100],[140,100]],falseCoordinate:121,
        exterior:[[[170,121],[170+30/21,120]],[[170,100],[140,100]]]},
    {side:'top',points:[[231,80],[200,100],[200,60]],falseCoordinate:231,
        exterior:[[[231,80],[230,80+20/31]],[[200,80],[200,60]]]},
    {side:'bottom',points:[[169,120],[200,100],[200,140]],falseCoordinate:169,
        exterior:[[[169,120],[170,120-20/31]],[[200,120],[200,140]]]},
];

for(const c of cases)test('an exterior endpoint on the '+c.side+' edge extension is not a protected port',()=>{
    const f=fixture(c.points),before=sourceDigest(f),group=sourceGeometryGroup(f.index,f.work,box,f.scope);
    assert.equal(sourceDigest(f),before,'Readonly query preserves all original state');
    assert.equal(group.exterior_certificate.before_sha256,group.exterior_certificate.after_sha256);
    assert.deepEqual(group.outside.map(p=>p.target.points),c.exterior,'All exterior vertices stay exact, including the extension endpoint');
    assert(group.outside.every(p=>p.target.stroke_width===1.25));
    assert(!group.protected_ports.some(p=>p.side===c.side&&p.coordinate===c.falseCoordinate));
    const refs=sourceGeometryPortReferences(group);
    assert.equal(refs.length,2,'Both actual clip intersections remain required');
    assert(refs.every(p=>p.source_point[0]>=170&&p.source_point[0]<=230&&p.source_point[1]>=80&&p.source_point[1]<=120));
});

test('a true corner retains both adjacent finite boundary ports',()=>{
    const f=fixture([[150,60],[170,80],[200,100],[250,140]]);
    const group=sourceGeometryGroup(f.index,f.work,box,f.scope);
    assert.deepEqual(group.protected_ports,[{side:'bottom',coordinate:225},{side:'left',coordinate:80},{side:'top',coordinate:170}]);
    assert.deepEqual(sourceGeometryPortReferences(group).map(p=>p.source_point),[[225,120],[170,80],[170,80]]);
    assert.deepEqual(group.outside.map(p=>p.target.points),[[[150,60],[170,80]],[[225,120],[250,140]]]);
    assert.equal(group.exterior_certificate.equivalent,true);
});
