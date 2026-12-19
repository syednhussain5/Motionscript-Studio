// Renderer: draws one scene on a canvas. It never changes the machine.

export function drawScene(context, program, objects, { guides = [], pixelRatio = 1 } = {}) {
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, program.width, program.height);
  drawGuides(context, guides);

  for (const object of objects) {
    context.save();
    context.translate(object.x, object.y);
    context.rotate((object.rotation * Math.PI) / 180);
    context.scale(object.scale / 100, object.scale / 100);
    context.fillStyle = `rgb(${object.color.join(",")})`;
    if (object.type === "CIRCLE") {
      context.beginPath();
      context.arc(0, 0, object.radius, 0, Math.PI * 2);
      context.fill();
    } else if (object.type === "RECTANGLE") {
      context.fillRect(-object.width / 2, -object.height / 2, object.width, object.height);
    } else {
      context.font = `600 ${object.size}px "Segoe UI", Roboto, Arial, sans-serif`;
      context.textAlign = "center";
      context.textBaseline = "middle";
      context.fillText(object.text, 0, 0);
    }
    context.restore();
  }
}

function drawGuides(context, guides) {
  context.save();
  context.strokeStyle = "#8fa9c4";
  context.setLineDash([4, 3]);
  for (const [start, ...rest] of guides) {
    context.beginPath();
    context.moveTo(start.x, start.y);
    for (const point of rest) context.lineTo(point.x, point.y);
    context.stroke();
  }
  context.restore();
}
