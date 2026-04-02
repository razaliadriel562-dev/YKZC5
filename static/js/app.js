// 领用弹窗逻辑
let currentMaterialId = null;

function setClaimMaterial(id, name, stock) {
    currentMaterialId = id;
    document.getElementById('modalMaterialName').textContent = `领取：${name}`;
    document.getElementById('modalMaterialId').value = id;
    document.getElementById('modalMaxStock').textContent = stock;
    document.getElementById('modalAmount').max = stock;
}

document.addEventListener('DOMContentLoaded', function() {
    const claimForm = document.getElementById('claimForm');
    if (claimForm) {
        claimForm.addEventListener('submit', function(e) {
            if (currentMaterialId) {
                this.action = `/claim/${currentMaterialId}`;
            }
        });
    }
});