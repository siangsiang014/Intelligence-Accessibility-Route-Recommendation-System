const form=document.getElementById('report-form');
const success=document.getElementById('report-success');
form.addEventListener('submit',event=>{
  event.preventDefault();
  const details=document.getElementById('report-details');
  if(details.value.trim().length<10){details.setCustomValidity('Describe the barrier in at least 10 non-space characters.');details.reportValidity();return;}
  details.setCustomValidity('');
  form.hidden=true;success.hidden=false;success.focus();
});
document.getElementById('report-details').addEventListener('input',event=>event.target.setCustomValidity(''));
document.getElementById('report-again').addEventListener('click',()=>{success.hidden=true;form.hidden=false;document.getElementById('report-location').focus();});
