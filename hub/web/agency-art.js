/* Arte local do hub. Coordenadas em pixels lógicos, origem no centro. */
(() => {
  "use strict";
  const green = "#00ff88", mint = "#00ffaa", blue = "#00d9ff", ink = "#07110d";
  const { sin, cos, PI } = Math, tau = 2 * PI;

  function brush(c) {
    c.lineCap = c.lineJoin = "round";
    function paint(fill, stroke, width = 1) {
      if (fill) { c.fillStyle = fill; c.fill(); }
      if (stroke) { c.strokeStyle = stroke; c.lineWidth = width; c.stroke(); }
    }
    function oval(x,y,w,h,...style) {
      c.beginPath();
      c.ellipse(x,y,w,h,0,0,tau);
      paint(...style);
    }
    function box(x,y,w,h,r,...style) {
      c.beginPath();
      c.roundRect(x,y,w,h,r);
      paint(...style);
    }
    function path(points, color, width = 1, fill) {
      c.beginPath();
      c.moveTo(points[0],points[1]);
      for (let j=2;j<points.length;j+=2) c.lineTo(points[j],points[j+1]);
      paint(fill,color,width);
    }
    function gradient(y,h,...colors) {
      const g = c.createLinearGradient(0,y,0,y+h);
      colors.forEach((color,j)=>g.addColorStop(j/(colors.length-1),color));
      return g;
    }
    return {oval,box,path,gradient};
  }

  function robot(ctx,i,state,t,dir) {
    const c = ctx;
    c.save();
    c.scale(dir < 0 ? -1 : 1,1);
    const {oval,box,path,gradient} = brush(c);
    const sleep = state === "sleeping", happy = state === "success";
    const fault = state === "error", busy = state === "working";
    const think = state === "thinking", review = state === "reviewing";
    const send = state === "sending", receive = state === "receiving";
    const wait = state === "waiting", clock = t + i*1.73;
    const pulse = sin(clock*3), phase = t%1;
    const light = fault ? "#ff667e" : happy ? green : receive || review ? blue : mint;
    const rim = "#537378", black = "#03090c";
    const metal = (y,h)=>gradient(y,h,"#62787d","#243238","#101b21","#04090d","#213137");
    function glow(n) {
      c.shadowColor = light;
      c.shadowBlur = n;
    }
    function joint(x,y,r) {
      oval(x,y,r,r,metal(y-r,2*r),rim);
      oval(x,y,r*.57,r*.57,black,"#344c50");
      oval(x,y,r*.25,r*.25,light);
    }

    // Plataforma, feixes de projeção e pés.
    oval(0,46,57,10,"#00120fea","#00795c");
    oval(0,44,57,10,"#09211f",light);
    oval(0,44,48,7,null,"#00ffaa66");
    for (let j=0;j<24;j++) {
      const a = j*tau/24 + t*.23;
      oval(53*cos(a),44+8.5*sin(a),1.4,.65,j%4 ? "#28736b" : blue);
    }
    path([-44,44,-59,19,59,19,44,44],null,1,gradient(19,25,"#00ffaa00","#00ffaa30"));
    for (const s of [-1,1]) {
      box(s*10-5,24,10,18,4,metal(24,18),rim);
      box(s*12-10,36,20,10,5,metal(36,10),rim);
      path([s*12-6,44,s*12+6,44],light,1.5);
    }

    const lift = sleep ? 3 : happy ? -3-Math.abs(pulse)*3 : sin(clock*2)*1.4;
    c.save();
    c.translate(0,lift);
    box(-17,-1,34,33,11,metal(-1,33),rim);
    box(-13,4,26,22,8,"#111e23","#314447");
    if (i===0) {
      path([-10,5,0,10,10,5],"#d4fff4",3);
      path([0,6,4,9,2,12,5,21,0,25,-5,21,-2,12,-4,9,0,6],green,1,"#009970");
    } else {
      joint(0,15,8);
      c.beginPath();
      c.arc(0,15,6,clock,clock+4.5);
      c.strokeStyle = light;
      c.lineWidth = 1.6;
      c.stroke();
    }

    // Braços com cotovelos independentes.
    for (const s of [-1,1]) {
      const y = sleep ? 28 : happy ? -14+2*pulse : think && s===1 ? 0 :
        18+(busy ? 5*sin(clock*11+s*1.5) : 2*pulse);
      const x = s*(happy ? 36 : 29);
      const limb = [s*16,8,s*24,happy ? 7 : 24,x,y];
      path(limb,rim,10);
      path(limb,"#101c21",8);
      joint(s*17,9,6);
      joint(s*24,limb[3],5);
      if (s===1 && (i===3 || i===6)) {
        c.save();
        c.translate(x,y);
        c.rotate(.48+.15*pulse);
        path([0,-17,0,11],mint,4);
        path([-2,10,0,16,2,10],blue,1,"#defaff");
        if (i===6) {
          box(-3,-19,6,6,1,rim);
          path([-3,-19,-4,-24,2,-31,4,-23,3,-19],blue,1,blue);
        }
        c.restore();
      }
      box(x-6,y-5,12,11,5,metal(y-5,11),rim);
      path([x-3,y+1,x+3,y+1],"#020709",1.6);
    }

    c.save();
    c.translate(2,-19+(sleep ? 5 : think ? -2 : 0));
    c.rotate(sleep ? .14 : think ? -.14 : fault ? .06*sin(t*24) : .025*pulse);
    const headset = [0,5,10].includes(i);
    if (headset) box(-28,-23,56,34,16,null,rim,3);
    else if (i!==11) {
      path([-13,-17,-17,-26],rim,2);
      oval(-17,-26,3,3,light);
    }
    for (const s of [-1,1]) {
      box(s*27-5,-7,10,18,5,metal(-7,18),rim);
      box(s*30-1,-3,2,10,1,light);
    }
    box(-27,-20,54,41,16,metal(-20,41),rim);
    box(-22,-14,47,31,13,gradient(-14,31,"#031015","#234348"),"#456267");
    box(-21,-13,45,28,12,gradient(-13,28,"#113138",black,"#031511"));
    path([-16,-7,-12,-10,3,-11],"#ffffff38",1.5);
    if (i===11) {
      box(-26,-24,52,17,8,gradient(-24,17,mint,"#00785c"),green);
      box(-3,-26,7,17,3,green);
      box(-29,-12,59,6,3,"#095948",mint);
    }
    const gaze = review ? 3*sin(4*t) : think ? 2 : 1;
    glow(5);
    for (const s of [-1,1]) {
      const x = 2+s*10+gaze, y = think ? -2 : busy ? 4 : 1;
      if (fault) {
        path([x-3,y-3,x+3,y+3],light,2.5);
        path([x-3,y+3,x+3,y-3],light,2.5);
      } else if (happy) path([x-4,y+1,x,y-3,x+4,y+1],light,3);
      else if (sleep || clock%4.1<.12) path([x-4,y+1,x,y+2,x+4,y+1],light,2);
      else {
        box(x-3.5,y-5,7,review ? 7 : 11,3.5,light);
        oval(x-1,y-3,1.4,1.4,"#f2ffff");
      }
    }
    glow(0);
    path([-2,9,2,fault ? 7 : 11,6,9],light,1.5);
    if (i===2) {
      for (const x of [-8,12]) box(x-9,-7,18,16,5,"#00d9ff15",blue,1.6);
      path([1,0,3,0],blue,2);
    }
    if (headset) {
      path([-29,5,-23,14,-10,14],rim,2.5);
      box(-13,11,9,5,2,black,mint);
    }
    c.restore();

    // Indicador lateral de atividade.
    c.save();
    c.translate(-45,-15);
    if (send || receive) {
      const s = send ? -1 : 1;
      for (let j=0;j<3;j++) {
        const y = s*(j*8+phase*8-12);
        path([-5,y,0,y+s*4,5,y],light,2);
      }
    } else if (happy) path([-8,0,-2,6,9,-7],green,3);
    else if (fault) {
      path([0,-9,0,2],light,3);
      oval(0,8,2,2,light);
    } else if (sleep) {
      for (let j=0;j<3;j++) oval(-j*4,-j*8-pulse,2+j,2+j,null,blue);
    } else if (review) {
      box(-8,-10,16,21,3,ink,blue);
      path([-5,0,-1,4,5,-4],mint,2);
      path([-10,pulse*9,10,pulse*9],blue);
    } else {
      for (let j=-1;j<=1;j++) {
        const h = wait ? 2 : think ? 2+2*cos(clock*5+j*2) : 3+2*sin(clock*4+j);
        box(j*6-1.5,-h,3,h*2,1.5,wait && Math.floor(t*3)%3!==j+1 ? rim : light);
      }
    }
    c.restore();

    c.save();
    c.translate(46,4+pulse);
    c.transform(1,-.12,0,1,0,0);
    const panel = (w=32,h=26)=>box(-w/2,-h/2,w,h,4,"#032724ef",blue);
    switch (i) {
      case 1:
        oval(0,0,15,15,ink,mint);
        oval(0,0,9,9,null,"#00795c");
        path([0,0,14*cos(clock*3),14*sin(clock*3)],green,2);
        path([5,6,14,16],blue,4);
        oval(0,0,8,8,"#00d9ff22",blue,2);
        oval(-4,-2,2,2,green);
        break;
      case 2:
      case 0:
        panel();
        path([0,-7,0,1,-10,1,-10,7, -10,1,10,1,10,7],mint);
        for (const [x,y] of [[0,-7],[-10,7],[10,7]]) box(x-3,y-2,6,4,1,green);
        break;
      case 3:
        panel(23,31);
        for (let j=0;j<5;j++) path([-7,j*5-10,j===4 ? 6*phase : 7,j*5-10],mint,1.5);
        break;
      case 4:
        panel();
        path([-13,0,13,0],blue);
        for (const x of [-10,0,10]) path([x-4,0,x,-5,x+4,0,x,5,x-4,0],mint,1,x ? ink : green);
        path([24*phase-12,-10,24*phase-12,10],blue,2);
        break;
      case 5:
        panel();
        for (let j=0;j<3;j++) box(-13+j*3,j*7-9,17+j,4,1,j===1 ? blue : green);
        path([26*phase-13,-11,26*phase-13,11],"white",1.5);
        break;
      case 6:
        oval(0,0,15,13,"#123638",mint);
        oval(6,6,4,4,ink);
        ["#ff719e","#ffce58",green,blue].forEach((color,j)=>oval(-10*cos(j),-9*sin(j),3,3,color));
        break;
      case 7:
        panel(19,34);
        path([-3,-14,3,-14],blue,2);
        path([0,6,-6,0,-5,-5,-2,-6,0,-3,3,-6,6,-4,6,0,0,6],mint,1,green);
        oval(0,13,1,1,mint);
        break;
      case 8:
        panel(30,21);
        path([-14,10,-18,15,17,15,14,10],blue,1,rim);
        path([-5,-4,-10,0,-5,4],green,2);
        path([5,-4,10,0,5,4],green,2);
        path([-2,6,2,-6],blue,2);
        break;
      case 9:
        panel();
        for (let j=0;j<4;j++) box(-13+j*7,6-j*3,4,5+j*3,1,blue);
        path([-13,1,-6,-6,0,-3,12,-11,7,-11,12,-11,12,-6],green,2);
        break;
      case 10:
        panel();
        path([-9,12,-10,18,-2,12],blue,1,ink);
        for (let j=-2;j<=2;j++) {
          const h = 3+4*Math.abs(sin(clock*6+j));
          path([j*5,-h,j*5,h],mint,2);
        }
        break;
      case 11:
        for (let j=-1;j<=1;j++) {
          box(-14,j*10-4,28,8,2,ink,blue);
          oval(-9,j*10,2,2,green);
          path([-3,j*10,9,j*10],rim,2);
        }
        break;
      case 12:
        path([0,-16,14,-11,12,5,7,12,0,17,-7,12,-12,5,-14,-11,0,-16],mint,2,ink);
        for (const y of [-6,1,8]) {
          path([-7,y,-5,y+2,-2,y-2],green,1.5);
          path([1,y,7,y],blue);
        }
    }
    c.restore();
    c.restore();
    // Mesa translúcida e teclado projetado.
    path([-37,28,37,28,46,39,-46,39,-37,28],mint,1,"#032a29d9");
    for (let row=0;row<2;row++) for (let j=-5;j<=5;j++)
      box(j*6-2,31+row*4,4,2,1,busy && (j+Math.floor(t*12))%4===0 ? green : "#00d9ff88");
    c.restore();
  }

  // Silhuetas em longitude e latitude, amostradas uma vez.
  const dots = [];
  const land = [
    [-168,66,-145,72,-124,68,-97,74,-56,51,-80,26,-91,30,-87,17,-78,9,-99,17,-125,48,-141,60,-165,56],
    [-74,78,-21,83,-19,69,-45,59],
    [-81,9,-65,12,-48,2,-35,-7,-48,-27,-55,-36,-68,-56,-75,-46,-71,-19,-81,-5],
    [-17,15,-10,36,11,37,32,31,44,12,52,11,41,-4,35,-23,20,-35,12,-29,8,2,-11,5],
    [-10,36,-9,45,9,54,20,71,42,66,88,76,139,71,178,65,160,51,137,55,120,28,105,9,99,23,78,7,68,25,51,29,42,14,33,34,20,40,12,45],
    [112,-22,131,-12,137,-17,144,-11,154,-28,145,-39,130,-32,114,-36],
    [96,5,119,1,141,-6,153,-11,112,-8],
    [130,31,145,46,143,36], [48,-12,50,-23,44,-26],
    [-9,50,-5,59,2,52], [166,-47,178,-36,175,-44]
  ];
  for (let lat=-84;lat<85;lat+=4) {
    const a = lat*PI/180, r = cos(a);
    for (let lon=-180;lon<180;lon+=4/r) {
      if (lat < -70 || land.some(p=>{
        let inside = false;
        for (let j=0,k=p.length-2;j<p.length;k=j,j+=2) {
          const y=p[j+1], v=p[k+1];
          if ((y>lat)!==(v>lat) && lon<p[j]+(lat-y)*(p[k]-p[j])/(v-y)) inside=!inside;
        }
        return inside;
      })) dots.push([lon*PI/180,r,-sin(a)]);
    }
  }

  function globe(ctx,t,active) {
    const c=ctx;
    c.save();
    const {oval}=brush(c);
    const color=active ? mint : green;
    const g=c.createRadialGradient(-15,-19,2,0,0,47);
    g.addColorStop(0,"#105053");
    g.addColorStop(.83,ink);
    g.addColorStop(1,"#00675d");
    oval(0,0,46,46,g,color);
    for (const r of [15,32]) {
      oval(0,0,r,46,null,"#00d9ff36");
      for (const s of [-1,1]) oval(0,s*r,Math.sqrt(46*46-r*r),3,null,"#00ffaa26");
    }
    const alpha=c.globalAlpha;
    for (const [lon,r,y] of dots) {
      const a=lon+t*.24, z=r*cos(a);
      if (z<=0) continue;
      c.globalAlpha=alpha*(.38+.62*z);
      oval(45*r*sin(a),45*y,.55+.7*z,1.24,active ? mint : green);
    }
    c.globalAlpha=alpha;
    for (const s of [-1,1]) {
      c.save();
      c.rotate(s*.55);
      oval(0,0,52,17,null,s>0 ? "#00ffaa88" : "#00d9ff88");
      const a=t*s*1.2+s;
      const x=52*cos(a),y=17*sin(a);
      oval(x,y,4,4,"#00ffaa33");
      oval(x,y,2.2,2.2,s>0 ? mint : blue);
      c.restore();
    }
    c.restore();
  }

  window.AgencyArt={robot,globe};
})();
