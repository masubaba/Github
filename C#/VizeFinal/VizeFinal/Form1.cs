namespace VizeFinal
{
    public partial class NotBilgisi : Form
    {
        public NotBilgisi()
        {
            InitializeComponent();
        }

        private void textBox2_TextChanged(object sender, EventArgs e)
        {

        }

        private void btn1_Click(object sender, EventArgs e)
        {
            int sayi1;
      
            sayi1 = Convert.ToInt32(tb1.Text) + Convert.ToInt32(tb2.Text);

           lbl1.Text = sayi1.ToString();
            if (sayi1 >= 50)
            {
                lbl2.Text = "Geçtiniz";
            }
            else
            {
                lbl2.Text = "Kaldınız";
            }

            lbl1.Text = (sayi1/2).ToString();

        } 
    }
}
