Add-Type -AssemblyName System.Windows.Forms
$form = New-Object System.Windows.Forms.Form
$form.Text = "MPF Form Filling"
$form.Name = "MPF"
$form.Width = 400
$form.Height = 300

$cb = New-Object System.Windows.Forms.ComboBox
$cb.Name = "FF_CB_38"
$cb.Items.Add("Select Annual Income")
$cb.Items.Add("Upto 1 Lakh")
$cb.Items.Add("1 Lakh to 2 Lakh")
$cb.Items.Add("2 Lakh to 4 Lakh")
$cb.Items.Add("4 Lakh to 7 Lakh")
$cb.Location = New-Object System.Drawing.Point(50, 50)
$cb.Width = 200

$form.Controls.Add($cb)
$form.ShowDialog()
